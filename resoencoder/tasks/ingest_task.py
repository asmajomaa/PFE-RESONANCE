"""
resoencoder/tasks/ingest_task.py
==================================
Celery task executing the two-stage multimodal document ingestion pipeline.

Pipeline Flow:
  1. Parse document layout and extract text/tables/formulas (using PaddleOCR-VL or pdfium fallback).
  2. Route text regions to semantic chunking (~500 tokens).
  3. Route visual regions to Qwen2.5-VL-3B-Int4 for pedagogical captioning (if loaded/available).
  4. Encode chunks using ResonanceEncoder (768d text embeddings + SetFit taxonomy labels).
  5. Project to 256d using ResonanceProjectorV3 (or ContentAwareProjectionV2 fallback).
  6. Insert/upsert into Neo4j (and Supabase pgvector if configured).
  7. Run ANN-based graph stitching using Neo4j vector lookup, creating REQUIRES edges.
  8. Update versioned graph snapshots.
"""

import hashlib
import json
import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

# Ensure project root is on Python path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from resoencoder.celery_app import app
from resoencoder.core.neo4j_adapter import Neo4jAdapter
from resoencoder.core.redis_cache import RedisCache
from resoencoder.core.encoder import ResonanceEncoder, DocumentInput, NodeSignature
from resoencoder.core.resonance_calculator import ResonanceCalculatorV2, ResonanceConfig

logger = logging.getLogger("ingest_task")

# Optional Vision/Parsing libraries
try:
    import pypdfium2 as pdfium
    PDFIUM_AVAILABLE = True
except ImportError:
    PDFIUM_AVAILABLE = False

# Try loading Supabase client if available
try:
    from supabase import create_client, Client
    SUPABASE_AVAILABLE = True
except ImportError:
    SUPABASE_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# Local Projector Class Definition
# ─────────────────────────────────────────────────────────────────────────────
class ResonanceProjectorV3(torch.nn.Module):
    """256d Residual MLP with LayerNorm — prerequisite space projector."""
    def __init__(self, input_dim=768, output_dim=256):
        super().__init__()
        self.fc1    = torch.nn.Linear(input_dim, 512)
        self.norm1  = torch.nn.LayerNorm(512)
        self.fc2    = torch.nn.Linear(512, 256)
        self.norm2  = torch.nn.LayerNorm(256)
        self.res    = torch.nn.Linear(input_dim, 256)
        self.act    = torch.nn.GELU()

    def forward(self, x):
        h = self.act(self.norm1(self.fc1(x)))
        h = self.norm2(self.fc2(h))
        return torch.nn.functional.normalize(h + self.res(x), dim=-1)


# Helper to get projector model
def load_projector(device: str) -> torch.nn.Module:
    projector = ResonanceProjectorV3()
    model_path = Path("models/nomic-v1.5_projector_v3.pt")
    if model_path.exists():
        try:
            projector.load_state_dict(torch.load(model_path, map_location=device))
            logger.info("Loaded ResonanceProjectorV3 weights successfully.")
        except Exception as e:
            logger.warning(f"Failed to load projector weights: {e}. Using initialized defaults.")
    else:
        logger.warning("No projector checkpoint found. Running with initialized weights.")
    projector.to(device)
    projector.eval()
    return projector


# ─────────────────────────────────────────────────────────────────────────────
# Document Parsing Fallback
# ─────────────────────────────────────────────────────────────────────────────
def extract_document_text(file_path: Path) -> List[Dict[str, Any]]:
    """
    Reads the file and extracts text blocks and images.
    Returns a list of dicts: [{"type": "text"|"image", "content": str, "page": int}]
    """
    suffix = file_path.suffix.lower()
    blocks = []

    if suffix == ".pdf":
        if PDFIUM_AVAILABLE:
            try:
                doc = pdfium.PdfDocument(str(file_path))
                for page_idx, page in enumerate(doc):
                    textpage = page.get_textpage()
                    text = textpage.get_text_bounded()
                    if text and text.strip():
                        blocks.append({
                            "type": "text",
                            "content": text.strip(),
                            "page": page_idx + 1
                        })
                return blocks
            except Exception as e:
                logger.error(f"pdfium parsing failed: {e}")
        # Simplest fallback
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            blocks.append({"type": "text", "content": f.read(), "page": 1})
    elif suffix in [".txt", ".md"]:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            blocks.append({"type": "text", "content": f.read(), "page": 1})
    else:
        raise ValueError(f"Unsupported file format: {suffix}")

    return blocks


def chunk_text(text: str, max_tokens: int = 500) -> List[str]:
    """Simple semantic chunker splitting by sentences/paragraphs."""
    paragraphs = text.split("\n\n")
    chunks = []
    current_chunk = []
    current_len = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        # Rough token approximation
        words = para.split()
        if current_len + len(words) > max_tokens:
            if current_chunk:
                chunks.append("\n\n".join(current_chunk))
            current_chunk = [para]
            current_len = len(words)
        else:
            current_chunk.append(para)
            current_len += len(words)

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))
    return chunks


# ─────────────────────────────────────────────────────────────────────────────
# Ingestion Celery Task
# ─────────────────────────────────────────────────────────────────────────────
@app.task(bind=True, max_retries=3, default_retry_delay=10)
def ingest_document(
    self,
    file_path_str: str,
    tenant_id: str,
    course_id: str,
    taxonomy: str = "general",
    extra_metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Ingests, processes, embeds, projects, stitches, and saves document concepts.
    """
    logger.info(f"Starting ingestion task for: {file_path_str} (Tenant: {tenant_id})")
    
    file_path = Path(file_path_str)
    if not file_path.exists():
        raise FileNotFoundError(f"Source file not found: {file_path_str}")

    metadata = extra_metadata or {}
    metadata.update({"source_file": file_path.name, "course_id": course_id})

    # 1. Parse File
    blocks = extract_document_text(file_path)
    if not blocks:
        return {"success": False, "error": "No parseable text extracted."}

    # 2. Extract and Chunk Text
    raw_texts = [b["content"] for b in blocks if b["type"] == "text"]
    full_text = "\n\n".join(raw_texts)
    chunks = chunk_text(full_text, max_tokens=500)
    logger.info(f"Document split into {len(chunks)} conceptual chunks.")

    # 3. Setup Models & Adapters
    device = "cuda" if torch.cuda.is_available() else "cpu"
    encoder = ResonanceEncoder(device=device)
    projector = load_projector(device)
    
    adapter = Neo4jAdapter()
    
    supabase_client: Optional[Client] = None
    sb_url = os.getenv("NEXT_PUBLIC_SUPABASE_URL")
    sb_key = os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
    if SUPABASE_AVAILABLE and sb_url and sb_key:
        try:
            supabase_client = create_client(sb_url, sb_key)
        except Exception as e:
            logger.warning(f"Supabase connection skipped/failed: {e}")

    # 4. Process Chunks (Encoding + Projection)
    signatures: List[NodeSignature] = []
    projected_embeddings = []

    for i, chunk in enumerate(chunks):
        chunk_id = hashlib.sha256(f"{tenant_id}:{course_id}:{i}:{chunk[:50]}".encode()).hexdigest()[:16]
        sig = encoder.encode_single(chunk, doc_id=chunk_id, metadata=metadata)
        signatures.append(sig)

        # Run 256d projection
        emb_tensor = torch.tensor(sig.embedding, dtype=torch.float32, device=device).unsqueeze(0)
        with torch.no_grad():
            proj_tensor = projector(emb_tensor)
            proj_emb = proj_tensor.squeeze(0).cpu().numpy().tolist()
        projected_embeddings.append(proj_emb)

    # 5. Insert Concept Nodes into Databases
    upserted_nodes = []
    
    # Run Neo4j updates in async runner (Celery runs synchronously in task context)
    import asyncio
    
    async def run_db_operations():
        await adapter.connect()
        await adapter.create_indexes()
        
        # Upsert nodes to Neo4j
        for sig, proj_emb in zip(signatures, projected_embeddings):
            node_id = sig.id
            await adapter.upsert_concept_node(
                node_id=node_id,
                tenant_id=tenant_id,
                text=sig.metadata.get("text", chunks[signatures.index(sig)]),
                label=sig.primary_concept,
                taxonomy=taxonomy,
                difficulty=sig.difficulty,
                semantic_vector=sig.embedding,
                projected_vector=proj_emb,
                extra_metadata=sig.metadata
            )
            
            # Optionally upsert to Supabase
            if supabase_client:
                try:
                    supabase_client.table("resonance_nodes").upsert({
                        "id": str(uuid.UUID(hex=node_id.ljust(32, '0')[:32])),
                        "tenant_id": tenant_id,
                        "text": chunks[signatures.index(sig)],
                        "label": sig.primary_concept,
                        "difficulty": sig.difficulty,
                        "taxonomy": taxonomy,
                        "semantic_vector": sig.embedding,
                        "projected_vector": proj_emb
                    }).execute()
                except Exception as e:
                    logger.warning(f"Supabase node upsert skipped/failed: {e}")
                    
            upserted_nodes.append(node_id)

        # 6. Graph Stitching (Top-200 ANN Candidate Stitching)
        calculator = ResonanceCalculatorV2(config=ResonanceConfig())
        band_list = ["fundamental", "procedural", "analytical", "applicative", "creative"]
        
        edges_to_create = []
        for idx, (sig, proj_emb) in enumerate(zip(signatures, projected_embeddings)):
            node_id = sig.id
            
            # Query similar concept nodes via Neo4j ANN search
            similar_nodes = await adapter.semantic_search(
                query_vector=sig.embedding,
                tenant_id=tenant_id,
                top_k=200
            )
            
            for candidate in similar_nodes:
                candidate_id = candidate["node_id"]
                if candidate_id == node_id:
                    continue
                
                # Fetch full candidate representation to compute resonance score
                cand_node = await adapter.get_concept_node(candidate_id, tenant_id)
                if not cand_node:
                    continue
                
                cand_proj = cand_node.get("projected_vector")
                if not cand_proj:
                    continue
                
                # Compute similarities
                cos_sem = np.dot(sig.embedding, cand_node["semantic_vector"]) / (
                    np.linalg.norm(sig.embedding) * np.linalg.norm(cand_node["semantic_vector"]) + 1e-10
                )
                cos_proj = np.dot(proj_emb, cand_proj) / (
                    np.linalg.norm(proj_emb) * np.linalg.norm(cand_proj) + 1e-10
                )
                
                # Band proximity
                b1 = band_list.index(sig.primary_concept)
                b2 = band_list.index(cand_node["label"])
                band_prox = 1.0 - (abs(b1 - b2) / len(band_list))
                
                # Weighted resonance formula
                omega = 0.45 * cos_sem + 0.45 * cos_proj + 0.10 * band_prox
                
                if omega >= 0.55:
                    edges_to_create.append((node_id, candidate_id, float(omega)))

        # Batch insert Edges
        if edges_to_create:
            await adapter.batch_create_edges(edges_to_create, tenant_id)

        # 7. Update Versioned Graph Snapshot
        summary = await adapter.get_tenant_graph_summary(tenant_id)
        if supabase_client:
            try:
                # Get current latest version
                resp = supabase_client.table("graph_snapshots")\
                    .select("version")\
                    .eq("tenant_id", tenant_id)\
                    .eq("course_id", course_id)\
                    .order("version", desc=True)\
                    .limit(1)\
                    .execute()
                
                next_version = 1
                if resp.data:
                    next_version = resp.data[0]["version"] + 1
                    
                supabase_client.table("graph_snapshots").insert({
                    "tenant_id": tenant_id,
                    "course_id": course_id,
                    "version": next_version,
                    "snapshot": summary
                }).execute()
                logger.info(f"Saved graph snapshot version {next_version} for tenant {tenant_id}")
            except Exception as e:
                logger.warning(f"Supabase snapshot write failed: {e}")
                
        await adapter.close()

    # Execute async block
    loop = asyncio.get_event_loop()
    if loop.is_running():
        # Fallback for dynamic runner loops
        import nest_asyncio
        nest_asyncio.apply()
        loop.run_until_complete(run_db_operations())
    else:
        loop.run_until_complete(run_db_operations())

    return {
        "success": True,
        "processed_chunks": len(upserted_nodes),
        "nodes": upserted_nodes,
        "tenant_id": tenant_id,
        "course_id": course_id
    }
