"""
core/engine.py
Part 4: ResonanceEngine - Main Orchestrator
High-level API that combines encoder, graph, and tuner.
"""

from typing import Dict, List, Optional, Union, Tuple, Any
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd
import re
import random
import logging
from pydantic import SecretStr

logger = logging.getLogger("resonance_engine")

def mask_key(key: str) -> str:
    """Masks a secret key for safe logging."""
    if not key or len(key) < 8: return "****"
    if isinstance(key, SecretStr):
        key = key.get_secret_value()
    return f"{key[:4]}...{key[-4:]}"
import torch
import os
from dotenv import load_dotenv

# Load environment variables for API keys
load_dotenv()

from .encoder import ResonanceEncoder
from .graph import ResonanceGraph
from .tuner import ResonanceTuner
from .vectordb_manager import VectorDBManager
from .content_generator import ContentGenerator, CognitiveBand, GenerationConfig
from .labeling import ActorCriticLabeler
from .agent_orchestrator import PedagogicalOrchestrator
from .mastery_manager import MasteryManager

logger = logging.getLogger(__name__)


def create_resonance_engine(
    model: Optional[str] = None,
    text_model: Optional[str] = None,
    resonance_dim: int = 768,
    frequency_bands: int = 64,
    resonance_threshold: float = 0.58,  # ω gate; the semantic_floor pre-filter (0.72) handles domain isolation
    device: Optional[str] = None
) -> 'ResonanceEngine':
    """
    Factory function to create and return a configured ResonanceEngine instance.
    
    Args:
        model: Sentence transformer model name (alias for text_model)
        text_model: Sentence transformer model name
        resonance_dim: Dimension for resonance vectors (passed to encoder)
        frequency_bands: Number of frequency bands for educational analysis
        resonance_threshold: Threshold for resonance connections in graph
        device: Computing device ('cuda', 'cpu', or None for auto)
        
    Returns:
        ResonanceEngine: Configured engine instance
    """
    effective_model = model or text_model or os.getenv('RESONANCE_TEXT_MODEL', 'nomic-ai/nomic-embed-text-v1.5')
    return ResonanceEngine(
        text_model=effective_model,
        resonance_dim=resonance_dim,
        frequency_dim=frequency_bands,
        graph_threshold=resonance_threshold,
        device=device
    )


class ResonanceEngine:
    """
    Main Resonance Engine - Complete system orchestrator.
    One-stop interface for all resonance operations.
    
    This engine coordinates:
    - ResonanceEncoder: Converts educational content to resonance signatures
    - ResonanceGraph: Stores and discovers pedagogical connections
    - ResonanceTuner: Generates learning materials and assessments
    - VectorDBManager: Provides scalable vector search and persistence
    """
    
    def __init__(
        self,
        text_model: str = 'nomic-ai/nomic-embed-text-v1.5',
        resonance_dim: int = 768,
        frequency_dim: int = 64,
        graph_threshold: float = 0.5,
        device: Optional[str] = None
    ):
        """
        Initialize complete Resonance Engine.
        
        Args:
            text_model: Sentence transformer model name for text encoding
            resonance_dim: Dimension for projected resonance embeddings
            frequency_dim: Number of frequency bands for educational analysis
            graph_threshold: Minimum resonance strength to create graph edges
            device: Computing device ('cuda', 'cpu', or None for auto-detect)
        """
        print("=" * 70)
        print("  INITIALIZING RESONANCE ENGINE")
        print("=" * 70)
        
        # Store configuration
        self.text_model_name = text_model
        self.resonance_dim = resonance_dim
        self.frequency_dim = frequency_dim
        self.graph_threshold = graph_threshold
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        
        # Initialize core components
        print("\n1. Initializing Encoder...")
        self.encoder = ResonanceEncoder(
            text_model_name=text_model,
            resonance_dim=resonance_dim,
            num_frequency_bands=frequency_dim,
            device=self.device
        )
        
        # Load band anchors for zero-shot classification
        anchors_path = Path(__file__).parent.parent.parent / ".encoder_cache" / "band_anchors.pkl"
        if anchors_path.exists():
            with open(anchors_path, "rb") as f:
                import pickle
                self.band_anchors = pickle.load(f)
            logger.info("Cognitive Band Anchors loaded.")
        else:
            logger.warning("Band anchors not found. Cognitive Band Classifier will be disabled.")
            self.band_anchors = None
        
        print("\n2. Initializing Graph...")
        self.graph = ResonanceGraph(threshold=graph_threshold, resonance_dim=self.encoder.embedding_dim)
        
        print("\n3. Initializing Tuner...")
        self.tuner = ResonanceTuner(encoder=self.encoder, graph=self.graph)
        
        db_path = os.getenv("RAG_DB_PATH", "./.vector_db")
        print(f"DEBUG: Passing embedding_dim={self.encoder.embedding_dim} to VectorDBManager at {db_path}")
        self.vector_db = VectorDBManager(
            db_path=db_path,
            embedding_dim=self.encoder.embedding_dim
        )
        
        # 5. Initialize Content Generator (LLM)
        primary_provider = os.getenv("PRIMARY_PROVIDER", "openrouter")
        logger.info(f"5. Initializing Content Generator (LLM) using {primary_provider}...")
        
        # Resolve the active provider's key/model from its own env var.
        provider_key_env = {
            "anthropic": "ANTHROPIC_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "cerebras": "CEREBRAS_API_KEY",
            "xai": "XAI_API_KEY",
            "openrouter": "OPENROUTER_API_KEY",
            "groq": "GROQ_API_KEY",
        }
        provider_default_model = {
            "anthropic": "claude-sonnet-4-6",
            "gemini": "gemini-2.0-flash",
            "cerebras": "llama-3.1-70b",
            "xai": "grok-beta",
            "openrouter": "mistralai/mistral-large",
            "groq": "llama-3.1-70b-versatile",
        }
        provider_key = os.getenv(provider_key_env.get(primary_provider, "OPENROUTER_API_KEY"), "")
        # Gemini: fall back to the AI-Studio key if the dedicated GEMINI_API_KEY is unset
        # (GeminiProvider also rotates through GOOGLE_API_KEY_2..N as a safety net).
        if primary_provider == "gemini" and not provider_key:
            provider_key = os.getenv("GOOGLE_API_KEY", "")

        # Ordered provider fallback chain: try the primary, then each of these in turn
        # until one succeeds (each loads its own key from env). Configurable via
        # LLM_FALLBACK_PROVIDERS (comma-separated); the primary is auto-excluded.
        default_chain = ["openrouter", "gemini", "xai", "cerebras", "groq"]
        chain_env = os.getenv("LLM_FALLBACK_PROVIDERS", ",".join(default_chain))
        fallback_providers = [
            p.strip() for p in chain_env.split(",")
            if p.strip() and p.strip() != primary_provider
        ]

        gen_config = GenerationConfig(
            primary_provider=primary_provider,
            fallback_providers=fallback_providers,
        )

        # Use SecretStr for transport
        self.generator = ContentGenerator(
            api_key=provider_key,
            provider_type=primary_provider,
            model_name=os.getenv("LLM_MODEL_NAME", provider_default_model.get(primary_provider, "mistralai/mistral-large")),
            config=gen_config,
        )
        
        # 6. Initialize Jules (System Maintenance Agent)
        jules_key = os.getenv("JULES_API_KEY", "")
        if jules_key:
            logger.info(f"6. Linking Jules System Agent (Key: {mask_key(jules_key)})...")
            self.jules_agent: Optional[Dict[str, str]] = {"api_key": jules_key, "status": "active", "role": "maintenance_sweep"}
        else:
            self.jules_agent = None
            
        # 7. Initialize Agentic Loop (Oracle)
        print("\n7. Initializing Resonance Oracle (Agentic Reasoning)...")
        self.labeler = ActorCriticLabeler(actor=self.encoder, critic=self.generator)
        self.orchestrator = PedagogicalOrchestrator(labeler=self.labeler, generator=self.generator)
        
        # Link real engine tools to the orchestrator
        self.orchestrator.tools["SearchGraph"].func = self._agent_tool_search_graph
        self.orchestrator.tools["SynthesizeLesson"].func = self._agent_tool_synthesize_lesson
        self.orchestrator.tools["VisualAnalyze"].func = self._agent_tool_visual_analyze

        # Phase 2.3: cheap no-LLM intent routing + semantic query cache for /chat
        from .intent_router import IntentRouter, SemanticQueryCache
        self.intent_router = IntentRouter()
        # Persistent, feedback-aware answer memory: the agent learns to answer
        # more questions for free over time (RAG over its own past answers), and
        # a thumbs-down prunes a bad answer so it's never reused.
        self.query_cache = SemanticQueryCache(threshold=0.95, persist_path=".query_cache_persist.json")
        
        # 8. Initialize Mastery Manager (Supabase Sync)
        print("\n8. Initializing Mastery Sync...")
        self.mastery = MasteryManager()
        
        # 9. Initialize Quality Auditor (Score Audit Loop)
        print("\n9. Initializing Quality Auditor...")
        from .quality_auditor import QualityAuditor
        self.quality_auditor = QualityAuditor(score_threshold=0.70)
        
        print("\n" + "=" * 70)
        print("  ENGINE READY")
        print("=" * 70)
        print(f"\nConfiguration:")
        print(f"  - Text Model: {text_model}")
        print(f"  - Resonance Dim: {resonance_dim}")
        print(f"  - Frequency Bands: {frequency_dim}")
        print(f"  - Graph Threshold: {graph_threshold}")
        print(f"  - Device: {self.device}")
        print("=" * 70 + "\n")

    async def initialize(self):
        """Async initialization for VectorDB and other async components."""
        await self.vector_db.initialize()
        logger.info("Resonance Engine async components initialized.")

    def run_quality_audit(self) -> Dict[str, Any]:
        """Run quality audit on the active graph and update metrics."""
        logger.info("Running real-time resonance score quality audit...")
        return self.quality_auditor.run_audit(self.graph)

    # =========================================================================
    # MATERIAL INGESTION
    # =========================================================================
    
    def process_educational_content(
        self,
        content: str,
        content_type: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Process educational content and add it to the resonance graph.
        
        Args:
            content: Educational content text to process
            content_type: Type of content ('theory', 'exercise', 'example', etc.)
            metadata: Additional metadata about the content
            
        Returns:
            Dict with success status, node_id, and graph impact information
        """
        try:
            if metadata is None:
                metadata = {}
            metadata['content_type'] = content_type
            
            node_id = self.ingest_text(content, metadata)
            connections = self.graph.get_node_connections(node_id)
            
            return {
                'success': True,
                'node_id': node_id,
                'graph_impact': {
                    'new_connections': len(connections),
                    'connections': connections
                }
            }
        except Exception as e:
            logger.error(f"Failed to process content: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_graph_data(self) -> Dict[str, Any]:
        """
        Export the current graph state for visualization.
        Returns a dictionary with 'nodes' and 'links'.
        """
        import networkx as nx
        G = self.graph.graph
        
        nodes = []
        links = []
        
        for node_id in G.nodes():
            node_attr = G.nodes[node_id]
            meta = node_attr.get('metadata', {})
            band = (node_attr.get('band')
                    or meta.get('resonance_band')
                    or meta.get('band')
                    or node_attr.get('primary_concept')
                    or 'fundamental')
            nodes.append({
                "id": node_id,
                "label": meta.get('title', meta.get('filename', f"Node {node_id}")),
                "type": node_attr.get('type', 'theory'),
                "primary_concept": band,
                "confidence": float(node_attr.get('confidence') or meta.get('confidence') or 0.0),
                "val": float(node_attr.get('difficulty') or meta.get('difficulty') or 1.0),
                "group": band,
                "metadata": meta
            })
            
        for u, v, data in G.edges(data=True):
            links.append({
                "source": u,
                "target": v,
                "strength": data.get('strength', 0.5)
            })
            
        return {"nodes": nodes, "links": links}

    def ingest_text(
        self, 
        text: str, 
        metadata: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Ingest text material into the engine (graph + vector DB).
        
        Args:
            text: Text content to ingest
            metadata: Material metadata (title, subject, difficulty, etc.)
            
        Returns:
            int: Node ID assigned in the resonance graph
        """
        if metadata is None:
            metadata = {}
            
        # 0. Compute embedding once — shared by band classification and signature encoding
        if self.encoder.text_model is not None:
            precomputed_emb = self.encoder.text_model.encode(text)
        else:
            precomputed_emb = self.encoder._hash_embed(text)
        precomputed_emb = np.array(precomputed_emb).flatten()

        # 0a. Zero-shot classify cognitive band (reuses precomputed embedding)
        band_info = self.classify_band(text, precomputed_embedding=precomputed_emb)
        metadata["resonance_band"] = band_info["band"]
        metadata["band_confidence"] = band_info["confidence"]
        metadata["band_source"] = band_info["source"]

        # Store raw text in metadata for direct retrieval (avoids async VectorDB bridge)
        metadata["_raw_text"] = text

        # 1. Generate resonance signature (reuses precomputed embedding)
        signature = self.encoder.encode_with_sentences(
            text,
            content_type=metadata.get('content_type', 'theory'),
            metadata=metadata,
            precomputed_embedding=precomputed_emb
        )
        
        # 2. Add to ResonanceGraph (calculates pedagogical connections)
        node_id = self.graph.add_node(
            signature,
            self.encoder.resonance_calculator,
            auto_connect=True
        )
        
        # 3. Prepare for VectorDB storage
        embedding_1d = np.array(signature['embedding']).flatten().tolist()
        
        def _deep_serialize(obj: Any) -> Any:
            """Recursively serialize numpy types for Arrow/Parquet compatibility."""
            if isinstance(obj, dict):
                return {k: _deep_serialize(v) for k, v in obj.items()}
            elif isinstance(obj, (list, tuple)):
                return [_deep_serialize(v) for v in obj]
            elif isinstance(obj, np.ndarray):
                return obj.flatten().tolist()
            elif isinstance(obj, (np.float32, np.float64, np.integer)):
                return obj.item()
            elif isinstance(obj, (datetime, pd.Timestamp)):
                return obj.isoformat()
            return obj

        serialized_signature = _deep_serialize(
            {k: v for k, v in signature.items() if k != 'embedding'}
        )
        
        # 4. Create vector record with meta_ prefix for DB schema
        vector_record = {
            "id": str(node_id),
            "vector": embedding_1d,
            "text": text,
            "resonance_signature": serialized_signature,
            "embedding_model_version": getattr(self.encoder, 'model_name', 'unknown')
        }
        
        for k, v in metadata.items():
            vector_record[f"meta_{k}"] = v
        
        # 5. Sync to VectorDB (non-blocking on failure)
        try:
            self.vector_db.ingest_batch([vector_record])
        except Exception as e:
            logger.warning(f"Vector DB sync failed for node {node_id}: {e}")

        return node_id

    def ingest_text_batch(
        self,
        texts: List[str],
        metadatas: Optional[List[Dict[str, Any]]] = None,
    ) -> List[int]:
        """Batch-ingest multiple texts in one pass (GPU-efficient).

        Instead of calling ingest_text() N times (N encode calls + N FAISS
        searches), this method:
        1. Batch-encodes all texts in one text_model.encode() call
        2. Batch-classifies bands via matrix multiply against anchor vectors
        3. Calls graph.add_nodes_batch() (single FAISS update)
        4. Batch-writes to VectorDB

        Returns list of node IDs.
        """
        if not texts:
            return []

        if metadatas is None:
            metadatas = [{} for _ in texts]

        # 1. Batch embed (single GPU forward pass)
        if self.encoder.text_model is not None:
            all_embeddings = self.encoder.text_model.encode(texts, batch_size=32)
        else:
            all_embeddings = np.array([self.encoder._hash_embed(t) for t in texts])
        all_embeddings = np.array(all_embeddings, dtype=np.float32)

        # 2. Batch classify bands
        for i, text in enumerate(texts):
            band_info = self.classify_band(text, precomputed_embedding=all_embeddings[i])
            metadatas[i]["resonance_band"] = band_info["band"]
            metadatas[i]["band_confidence"] = band_info["confidence"]
            metadatas[i]["band_source"] = band_info["source"]
            metadatas[i]["_raw_text"] = text

        # 3. Batch encode signatures (reuses precomputed embeddings)
        from .encoder import DocumentInput
        docs = [
            DocumentInput(id=None, text=texts[i], metadata=metadatas[i])
            for i in range(len(texts))
        ]
        signatures = self.encoder.encode_documents(
            docs,
            show_progress=False,
            precomputed_embeddings=list(all_embeddings),
        )

        # 4. Batch add to graph
        node_sigs = [sig.to_graph_signature() if hasattr(sig, 'to_graph_signature') else sig.to_dict() for sig in signatures]
        from .graph import NodeSignature as GraphNodeSignature
        graph_sigs = []
        for i, sig in enumerate(signatures):
            sd = sig.to_dict() if hasattr(sig, 'to_dict') else sig
            gs = GraphNodeSignature(
                embedding=sd.get('embedding', []),
                frequency_profile=sd.get('frequency_profile', []),
                concept_distribution=sd.get('concept_distribution', {}),
                metadata={**metadatas[i], **(sd.get('metadata', {}))},
                projected_embedding=sd.get('projected_embedding'),
                primary_concept=sd.get('primary_concept', ''),
                confidence=sd.get('confidence', 0.0),
            )
            graph_sigs.append(gs)
        node_ids = self.graph.add_nodes_batch(graph_sigs)

        # 5. Batch write to VectorDB
        def _deep_serialize(obj):
            if isinstance(obj, dict):
                return {k: _deep_serialize(v) for k, v in obj.items()}
            elif isinstance(obj, (list, tuple)):
                return [_deep_serialize(v) for v in obj]
            elif isinstance(obj, np.ndarray):
                return obj.flatten().tolist()
            elif isinstance(obj, (np.float32, np.float64, np.integer)):
                return obj.item()
            elif isinstance(obj, (datetime, pd.Timestamp)):
                return obj.isoformat()
            return obj

        vector_records = []
        for i, (node_id, sig) in enumerate(zip(node_ids, signatures)):
            sd = sig.to_dict() if hasattr(sig, 'to_dict') else sig
            embedding_1d = np.array(sd['embedding']).flatten().tolist()
            serialized = _deep_serialize({k: v for k, v in sd.items() if k != 'embedding'})
            record = {
                "id": str(node_id),
                "vector": embedding_1d,
                "text": texts[i],
                "resonance_signature": serialized,
                "embedding_model_version": getattr(self.encoder, 'model_name', 'unknown'),
            }
            for k, v in metadatas[i].items():
                record[f"meta_{k}"] = v
            vector_records.append(record)

        try:
            self.vector_db.ingest_batch(vector_records)
        except Exception as e:
            logger.warning(f"Vector DB batch sync failed: {e}")

        return node_ids

    def classify_band(self, text: str, precomputed_embedding: Optional[np.ndarray] = None) -> Dict[str, Any]:
        """Classify cognitive band using anchor cosine similarity.

        Args:
            text: Text to classify.
            precomputed_embedding: If provided, skip the encode call (avoids
                redundant GPU forward pass when the caller already has the embedding).
        """
        if not hasattr(self, 'band_anchors') or not self.band_anchors:
            return {"band": "Unknown", "confidence": 0.0, "source": "none"}

        # 1. Use precomputed embedding or generate one
        if precomputed_embedding is not None:
            embedding = np.array(precomputed_embedding).flatten()
        elif self.encoder.text_model is not None:
            embedding = self.encoder.text_model.encode(text)
        else:
            embedding = self.encoder._hash_embed(text)
        embedding = np.array(embedding).flatten()
        
        # L2 normalize
        norm = np.linalg.norm(embedding)
        if norm > 0:
            embedding = embedding / norm
        
        # Compute cosine similarity
        best_band = "Unknown"
        best_score = -1.0
        for band, anchor in self.band_anchors.items():
            anchor_vec = np.array(anchor).flatten()
            if len(embedding) != len(anchor_vec):
                if len(anchor_vec) > len(embedding):
                    anchor_vec = anchor_vec[:len(embedding)]
                else:
                    anchor_vec = np.pad(anchor_vec, (0, len(embedding) - len(anchor_vec)))
                # Re-normalize normalized vector after dimension resizing
                norm_a = np.linalg.norm(anchor_vec)
                if norm_a > 0:
                    anchor_vec = anchor_vec / norm_a
            
            score = float(np.dot(embedding, anchor_vec))
            if score > best_score:
                best_score = score
                best_band = band
                
        # Canonical taxonomy alignment. The anchor pickle uses a Bloom-ish label
        # set (Fundamental/Procedural/Analytical/Evaluative/Creative); map it to
        # the canonical bands used by the cascade, conformal gate, and graph
        # BAND_ORDER (fundamental/foundational/applied/analytical/creative) so
        # `resonance_band` is consistent everywhere — edge typing, display, and
        # the committee vote. Unknown labels fall back to lowercase.
        _ANCHOR_TO_CANONICAL = {
            "fundamental": "fundamental",
            "foundational": "foundational",
            "procedural": "applied",
            "applicative": "applied",
            "applied": "applied",
            "analytical": "analytical",
            "evaluative": "analytical",
            "creative": "creative",
        }
        canonical_band = _ANCHOR_TO_CANONICAL.get(str(best_band).lower(), str(best_band).lower())
        source = "layer1_anchor" if best_score > 0.85 else "layer2_deberta"
        return {"band": canonical_band, "confidence": best_score, "source": source}
        
    def ingest_batch(self, materials: List[Dict[str, Any]]) -> List[int]:
        """
        Ingest multiple materials efficiently.
        
        Args:
            materials: List of dicts with 'text'/'content'/'lesson' and 'metadata'
            
        Returns:
            List of assigned node IDs
        """
        node_ids = []
        try:
            for m in materials:
                text = m.get('text')
                if text is None:
                    text = m.get('content')
                if text is None:
                    text = m.get('lesson')
                    
                if text is None:
                    continue
                metadata = m.get('metadata', {})
                node_id = self.ingest_text(text, metadata)
                node_ids.append(node_id)
            return node_ids
        except Exception as e:
            import traceback
            logger.error(f"Batch ingestion failed: {e}\n{traceback.format_exc()}")
            raise

    # =========================================================================
    # QUERY & RETRIEVAL
    # =========================================================================
    
    def query(
        self,
        query_text: str,
        top_k: int = 5,
        threshold: float = 0.3,
        filters: Optional[str] = None,
        mode: str = "hybrid"
    ) -> List[Dict[str, Any]]:
        """
        Query materials using hybrid, vector-only, or graph-only mode.
        
        Args:
            query_text: Search query text
            top_k: Maximum results to return
            threshold: Minimum resonance strength for inclusion
            filters: Optional filter string for vector DB
            mode: Query mode ('hybrid', 'vector', or 'graph')
            
        Returns:
            List of result dicts with resonance scores and metadata
        """
        # Encode query
        if self.encoder.text_model is not None:
            query_vector_raw = self.encoder.text_model.encode(query_text)
        else:
            query_vector_raw = self.encoder._hash_embed(query_text)
        query_vector = np.array(query_vector_raw).flatten()
        # L2-normalize so FAISS IndexFlatIP returns cosine similarity, not dot-product
        qv_norm = np.linalg.norm(query_vector)
        if qv_norm > 1e-8:
            query_vector = query_vector / qv_norm
        query_sig = self.encoder.encode_text(query_text)

        if mode == "vector":
            vector_results = self.vector_db.search(query_vector, top_k=top_k, filters=filters)
            return [
                {
                    "id": row["id"],
                    "node_id": row["id"],
                    "text": row["text"],
                    "resonance_strength": row.get("score", 0.0),
                    "metadata": {
                        k.replace("meta_", ""): v 
                        for k, v in row.items() 
                        if isinstance(k, str) and k.startswith("meta_")
                    }
                } 
                for _, row in vector_results.iterrows()
            ]

        if mode == "graph":
            results = []
            for node_id, data in self.graph.graph.nodes(data=True):
                node_sig = data.get('signature')
                if node_sig is None:
                    continue
                res = self.encoder.calculate_resonance(query_sig, node_sig)
                if res['strength'] >= threshold:
                    results.append({
                        'node_id': node_id,
                        'metadata': data.get('metadata', {}),
                        'resonance_strength': res['strength'],
                        'resonance_type': res.get('type', 'semantic')
                    })
            results.sort(key=lambda x: x['resonance_strength'], reverse=True)
            return results[:top_k]

        # Hybrid mode (default): Vector search + Graph re-ranking
        vector_results = self.vector_db.search(query_vector, top_k=top_k * 2, filters=filters)
        hybrid_results = []
        
        for _, row in vector_results.iterrows():
            node_sig = {
                "embedding": row["vector"],
                "frequency_profile": self.encoder._simple_frequency_profile(
                    row["vector"], 
                    self.encoder.num_frequency_bands
                ),
                "timestamp": None,
                "content_type": row.get("meta_content_type", "theory")
            }
            
            res = self.encoder.calculate_resonance(query_sig, node_sig)
            
            if res['strength'] >= threshold:
                hybrid_results.append({
                    "id": row["id"],
                    "node_id": row["id"],
                    "text": row["text"],
                    "resonance_strength": res['strength'],
                    "resonance_type": res.get('type', 'semantic'),
                    "semantic_score": res.get('semantic_score', 0),
                    "frequency_score": res.get('frequency_score', 0),
                    "metadata": {
                        k.replace("meta_", ""): v 
                        for k, v in row.items() 
                        if isinstance(k, str) and k.startswith("meta_")
                    }
                })
        
        hybrid_results.sort(key=lambda x: x['resonance_strength'], reverse=True)
        return hybrid_results[:top_k]

    def find_materials(self, **kwargs) -> List[Dict[str, Any]]:
        """
        Find materials by metadata fields using VectorDB filters.
        
        Args:
            **kwargs: Metadata key-value pairs to filter by
            
        Returns:
            List of matching material dicts
        """
        try:
            from .vectordb_manager import FilterBuilder
            fb = FilterBuilder()
            for k, v in kwargs.items():
                fb.eq(f"meta_{k}", v)
            return self.vector_db.search_by_metadata(fb)
        except Exception as e:
            logger.error(f"Error finding materials: {e}")
            return []

    def get_material(self, node_id: int) -> Dict[str, Any]:
        """Return a node's full data from the graph (primary) with vector DB fallback."""
        node_data = self.graph.get_node(node_id)
        if not node_data:
            return {}
        
        # Primary: pull raw text from graph metadata (stored during ingestion)
        meta = node_data.get('metadata', {})
        raw_text = meta.get('_raw_text', '')
        
        if raw_text:
            node_data['content'] = raw_text
        else:
            # Fallback: try vector DB (may be empty due to async flush lag)
            try:
                vector_record = self.vector_db.get_by_id_sync(node_id)
                if vector_record is not None:
                    node_data['content'] = vector_record.get('text', '')
                else:
                    node_data['content'] = ''
            except Exception as e:
                logger.warning(f"Could not retrieve text for node {node_id} from vector DB: {e}")
                node_data['content'] = ''
            
        return node_data

    # =========================================================================
    # LEARNING PATH & ROADMAP GENERATION
    # =========================================================================
    
    def generate_learning_path(
        self, 
        start_node: int, 
        target_concepts: List[str]
    ) -> Dict[str, Any]:
        """
        Generate a learning path using graph resonance weights.
        
        Args:
            start_node: Starting node ID
            target_concepts: List of target concept names to reach
            
        Returns:
            Dict with success status and structured learning path
        """
        try:
            # Find target nodes via metadata or vector search
            target_node_ids = []
            for concept in target_concepts:
                matches = self.find_materials(subject=concept)
                if matches:
                    match = matches[0]
                    node_id = match['metadata'].get('node_id') or match.get('id')
                    if node_id is not None:
                        target_node_ids.append(int(node_id) if isinstance(node_id, str) else node_id)
                
                if not target_node_ids:
                    query_results = self.query(concept, top_k=1)
                    if query_results:
                        node_id = query_results[0].get('id')
                        if node_id is not None:
                            target_node_ids.append(int(node_id) if isinstance(node_id, str) else node_id)
            
            if not target_node_ids:
                return {"success": False, "error": "No matching nodes found for target concepts"}

            target_node = target_node_ids[0]
            graph_nodes = set(self.graph.graph.nodes())
            
            # Validate nodes exist in graph
            if start_node not in graph_nodes:
                if not graph_nodes:
                    return {"success": False, "error": "Graph is empty"}
                start_node = next(iter(graph_nodes))
            if target_node not in graph_nodes:
                candidates = [n for n in graph_nodes if n != start_node]
                if not candidates:
                    return {"success": False, "error": "Only one node in graph"}
                target_node = candidates[0]

            # Find shortest path weighted by resonance strength
            path = self.graph.get_path(start_node, target_node)
            if not path:
                path = [start_node, target_node]

            # Build step-by-step learning plan
            steps = []
            for i, nid in enumerate(path):
                try:
                    node_data = self.graph.get_node(nid)
                    meta = node_data.get('metadata', {})
                except Exception:
                    meta = {}
                steps.append({
                    'step': i + 1,
                    'id': nid,
                    'node_id': nid,
                    'title': meta.get('title', f"Material {nid}"),
                    'type': meta.get('content_type', 'content'),
                    'description': meta.get('subject', 'Educational material'),
                    'key_concepts': meta.get('tags', []),
                    'metadata': meta
                })
            
            # Calculate path strength (average edge resonance)
            edge_strengths = [
                self.graph.graph.edges[u, v]['strength']
                for u, v in zip(path[:-1], path[1:])
                if self.graph.graph.has_edge(u, v)
            ]
            path_strength = np.mean(edge_strengths) if edge_strengths else 0.0
            
            # Estimate time (15 mins per theory node, 30 per exercise)
            total_time = 0
            for step in steps:
                step_time = 30 if step['type'] == 'exercise' else 15
                step['estimated_time'] = step_time
                total_time += step_time

            return {
                'success': True,
                'learning_path': {
                    'path_length': len(path),
                    'path_strength': float(path_strength),
                    'total_estimated_time': total_time,
                    'steps': steps
                }
            }
        except Exception as e:
            logger.error(f"Failed to generate learning path: {e}")
            return {'success': False, 'error': str(e)}

    def generate_learning_roadmap(
        self, 
        start_node_id: int, 
        end_node_id: Optional[int] = None, 
        max_steps: int = 5
    ) -> Dict[str, Any]:
        """Delegate to tuner for advanced roadmap generation."""
        return self.tuner.generate_learning_roadmap(
            start_node_id, 
            end_node_id, 
            max_steps
        )

    def create_study_plan(
        self,
        starting_nodes: List[int],
        learning_goals: List[str],
        time_available: int = 60
    ) -> Dict[str, Any]:
        """
        Create a multi-session study plan based on available time and goals.
        Satisfies the interface expected by run_demo.py.
        """
        try:
            # For the demo, we'll generate paths for each goal and group them into sessions
            sessions = []
            coverage = 0.0
            total_nodes = len(self.graph.graph.nodes())
            
            if not starting_nodes:
                return {"success": False, "error": "No starting nodes provided"}
                
            start_node = starting_nodes[0]
            
            for i, goal in enumerate(learning_goals):
                path_res = self.generate_learning_path(start_node, [goal])
                if path_res['success']:
                    path = path_res['learning_path']
                    sessions.append({
                        'session_number': i + 1,
                        'goal': f"Master {goal}",
                        'estimated_time': path['total_estimated_time'],
                        'steps': path['steps']
                    })
                    coverage += len(path['steps']) / max(1, total_nodes)
            
            # Cap coverage at 1.0
            coverage = min(1.0, coverage)
            
            return {
                'success': True,
                'study_plan': {
                    'sessions': sessions,
                    'coverage': coverage,
                    'confidence_score': 0.85, # Default confidence for the plan
                    'total_estimated_time': sum(s['estimated_time'] for s in sessions)
                }
            }
        except Exception as e:
            logger.error(f"Failed to create study plan: {e}")
            return {'success': False, 'error': str(e)}

    # =========================================================================
    # STUDENT ANALYSIS & ASSESSMENT
    # =========================================================================
    
    def analyze_student_understanding(
        self, 
        answer: str, 
        context: Optional[Union[int, str, Dict[str, Any]]] = None,
        context_text: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Analyze student answer via resonance comparison with lesson content.
        
        Args:
            answer: Student's answer text
            context_node_id: Graph node ID of the lesson (optional)
            context_text: Topic keyword to search for lesson if node_id not provided
            
        Returns:
            Dict with understanding metrics and feedback
        """
        try:
            if not answer or not answer.strip():
                return {
                    'success': True,
                    'understanding_level': 0.0,
                    'semantic_resonance': 0.0,
                    'structural_resonance': 0.0,
                    'feedback': "No answer provided."
                }

            # Encode student answer
            answer_sig = self.encoder.encode_text(answer)
            
            # Get lesson signature
            lesson_sig = None
            if isinstance(context, int):
                lesson_node = self.graph.get_node(context)
                lesson_sig = lesson_node.get('signature', lesson_node)
            elif isinstance(context, dict) and 'expected_answer' in context:
                lesson_sig = self.encoder.encode_text(context['expected_answer'])
            elif context_text:
                # context_text IS the lesson content — encode it directly.
                # Do NOT search the vector_db: that returns stored document embeddings
                # which use a different prefix from the query, depressing cosine scores.
                lesson_sig = self.encoder.encode_text(context_text)
            elif isinstance(context, str):
                lesson_sig = self.encoder.encode_text(context)

            
            # Calculate resonance metrics
            # Guard: if no context was resolved, fall back to self-comparison
            if lesson_sig is None:
                lesson_sig = answer_sig
            res = self.encoder.calculate_resonance(answer_sig, lesson_sig)

            # --- Calibrated understanding score ---
            # The raw resonance `strength` is always compressed to 50-65% due to
            # missing temporal/band/content defaults. Instead we use the semantic
            # cosine component (the only reliable signal for answer quality) and
            # stretch it from its real range [0.35, 0.95] → [0.0, 1.0].
            try:
                a_emb = np.array(answer_sig.get('embedding', []), dtype=np.float32)
                l_emb = np.array(lesson_sig.get('embedding', []), dtype=np.float32)
                if a_emb.size > 0 and l_emb.size > 0:
                    cos_raw = float(
                        np.dot(a_emb, l_emb) /
                        (np.linalg.norm(a_emb) * np.linalg.norm(l_emb) + 1e-8)
                    )
                    # Calibrated stretch: below 0.30 = off-topic (0), above 0.88 = perfect (1)
                    LOW, HIGH = 0.30, 0.88
                    understanding_level = float(np.clip((cos_raw - LOW) / (HIGH - LOW), 0.0, 1.0))
                else:
                    understanding_level = float(res['strength'])
            except Exception:
                understanding_level = float(res['strength'])

            if understanding_level >= 0.75:
                feedback = "Excellent resonance! Your answer aligns strongly with the core concepts."
            elif understanding_level >= 0.50:
                feedback = "Good understanding. Some key concepts could be elaborated further."
            elif understanding_level >= 0.25:
                feedback = "Partial alignment detected. Review the fundamental concepts for deeper understanding."
            else:
                feedback = "Low resonance with the lesson content. Consider re-reading the source material."

            return {
                'success': True,
                'understanding_level': understanding_level,
                'semantic_resonance': float(res.get('semantic_score', 0)),
                'structural_resonance': float(res.get('frequency_score', 0)),
                'feedback': feedback,
                'feedback_recommendations': [feedback],
                'improvement_suggestions': []
            }
        except Exception as e:
            logger.error(f"Failed to analyze student understanding: {e}")
            return {'success': False, 'error': str(e)}

    def analyze_student(self, quiz_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Delegate to tuner for student performance analysis."""
        return self.tuner.analyze_student_performance(quiz_results)

    # =========================================================================
    # CONTENT GENERATION (via Tuner)
    # =========================================================================
    
    async def generate_summary(
        self, 
        node_id: int, 
        num_sentences: int = 3
    ) -> Dict[str, Any]:
        """
        Generate a concise summary for a node using ContentGenerator.
        Aligned with Use Case: 'Consume AI Study Summaries'.
        """
        try:
            node = self.get_material(node_id)
            content = node.get('content', '')
            title = node.get('metadata', {}).get('title', f'Material {node_id}') if node else f'Material {node_id}'
            used_fallback = False
            if not content:
                # No text at all — best-effort extractive summary from the tuner.
                summary = self.tuner.generate_summary(node_id, num_sentences)
            else:
                summary = ""
                try:
                    res = await self.generator.generate_summary(content, band="fundamental")
                    c = getattr(res, 'content', None)
                    # The generator returns a SummaryContent (fields: key_takeaway,
                    # deep_dive, check_question, …) OR, when validation falls back, a
                    # raw dict (sometimes nested as {'summary': {...}}). Extract clean
                    # PROSE from any of these — never str(dict), which leaked the
                    # Python repr into the UI.
                    if isinstance(c, dict) and isinstance(c.get('summary'), dict):
                        c = c['summary']

                    def _field(obj, name):
                        if obj is None:
                            return ""
                        if isinstance(obj, dict):
                            return obj.get(name) or ""
                        return getattr(obj, name, "") or ""

                    takeaway = str(_field(c, 'key_takeaway')).strip()
                    deep = str(_field(c, 'deep_dive')).strip()
                    check = str(_field(c, 'check_question')).strip()
                    parts = [p for p in (takeaway, deep) if p]
                    summary = "\n\n".join(parts)
                    if check:
                        summary += f"\n\n💡 Check yourself: {check}"
                    # Plain-string content (rare): use it directly.
                    if not summary.strip() and isinstance(c, str):
                        summary = c.strip()
                except Exception as e:
                    logger.error(f"Summary generation failed: {e}")
                    summary = ""
                # Content-grounded fallback: never return an empty/failed summary
                # when we have the material text.
                if not summary or not summary.strip():
                    summary = self._template_summary_from_content(content, num_sentences + 1)
                    used_fallback = bool(summary)

            return {'node_id': node_id, 'title': title, 'summary': summary,
                    'fallback': used_fallback, 'success': True}
        except Exception as e:
            logger.error(f"Summary generation failed for node {node_id}: {e}")
            return {'node_id': node_id, 'summary': "Summary synthesis failed.", 'success': False}

    # =========================================================================
    # OFFLINE TEMPLATE FALLBACKS (content-grounded, no LLM)
    # =========================================================================
    # These run directly off the node's raw text so a transient LLM outage never
    # leaves the teacher with an empty quiz/exercise/summary. The questions are
    # real (extracted from the actual material), not fabricated placeholders.

    @staticmethod
    def _split_sentences(content: str) -> List[str]:
        sents = re.split(r'(?<=[.!?])\s+|\n+', content or "")
        return [s.strip() for s in sents if 30 <= len(s.strip()) <= 260]

    @staticmethod
    def _key_terms(text: str, min_len: int = 5) -> List[str]:
        """Distinct content words, longest first (proxy for salience)."""
        words = [str(w) for w in re.findall(rf'\b[A-Za-zÀ-ÿ]{{{min_len},}}\b', text or "")]
        seen, out = set(), []
        for w in sorted(words, key=len, reverse=True):
            lw = w.lower()
            if lw not in seen:
                seen.add(lw)
                out.append(w)
        return out

    def _template_quiz_from_content(self, content: str, title: str, num_questions: int = 5) -> List[Dict[str, Any]]:
        """Fill-in-the-blank MCQs built from real sentences in the material."""
        sentences = self._split_sentences(content)
        if not sentences:
            return []
        sentences = sorted(set(sentences), key=len, reverse=True)[: num_questions * 2]
        pool = self._key_terms(content)  # distractor pool drawn from the same text
        questions: List[Dict[str, Any]] = []
        for sent in sentences:
            words = [str(w) for w in re.findall(r'\b[A-Za-zÀ-ÿ]{5,}\b', sent)]
            if not words:
                continue
            answer = max(words, key=len)
            stem = re.sub(rf'\b{re.escape(answer)}\b', '_____', sent, count=1)
            distractors = [t for t in pool if t.lower() != answer.lower()]
            random.shuffle(distractors)
            options = [answer] + distractors[:3]
            while len(options) < 4:
                options.append("—")
            random.shuffle(options)
            questions.append({
                "question": f"Complete the statement: {stem}",
                "options": options,
                "correct_answer": answer,
            })
            if len(questions) >= num_questions:
                break
        return questions

    def _template_exercises_from_content(self, content: str, title: str, num_exercises: int = 3) -> List[Dict[str, Any]]:
        """Short-answer prompts referencing real concepts from the material."""
        # Prefer capitalised multi-letter concepts; fall back to long words.
        concepts = self._key_terms(content, min_len=6)
        if not concepts:
            concepts = [title or "this material"]
        templates = [
            ("Explain", "Explain «{c}» in your own words and give a concrete example drawn from “{t}”.", "Beginner"),
            ("Analyze", "Analyze how «{c}» relates to the other key ideas covered in “{t}”.", "Intermediate"),
            ("Apply", "Describe a real-world situation where «{c}» applies, and justify your reasoning.", "Advanced"),
        ]
        exercises: List[Dict[str, Any]] = []
        for i in range(num_exercises):
            concept = concepts[i % len(concepts)]
            verb, tmpl, difficulty = templates[i % len(templates)]
            exercises.append({
                "title": f"{verb}: {concept}",
                "description": tmpl.format(c=concept, t=title or "this material"),
                "difficulty": difficulty,
            })
        return exercises

    def _template_summary_from_content(self, content: str, num_sentences: int = 4) -> str:
        """Extractive summary: the leading informative sentences of the material."""
        sentences = self._split_sentences(content)
        return " ".join(sentences[:num_sentences]) if sentences else ""

    async def generate_quiz(
        self,
        node_id: Union[int, List[int]],
        num_questions: int = 3,
        band_override: Optional[str] = None,
        guidance: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generate a validated quiz for a node using ContentGenerator.
        Aligned with Use Case: 'Generate AI Assessments' & 'Complete Quizzes'.
        """
        title = f'Material {node_id}'
        try:
            if isinstance(node_id, list):
                contents = []
                titles = []
                band = 'fundamental'
                for nid in node_id:
                    node = self.get_material(nid)
                    if node and node.get('content'):
                        contents.append(node.get('content', ''))
                    node_title = node.get('metadata', {}).get('title') if node else None
                    if node_title and node_title not in titles:
                        titles.append(node_title)
                content = "\n\n---\n\n".join(contents)
                title = " & ".join(titles) if titles else f"Multi-source ({len(node_id)} materials)"
            else:
                node = self.get_material(node_id)
                content = node.get('content', '') if node else ''
                title = node.get('metadata', {}).get('title', title) if node else title
                band = node.get('metadata', {}).get('resonance_band', 'fundamental') if node else 'fundamental'

            # An explicit cognitive-band override (e.g. a teacher asking to make the
            # quiz "harder/more profound") takes precedence over the node's own band.
            if band_override:
                band = band_override

            if not content:
                questions = self.tuner.generate_quiz(node_id[0] if isinstance(node_id, list) else node_id, num_questions=num_questions)
            else:
                try:
                    res = await self.generator.generate_quiz(content, band, num_questions=num_questions, guidance=guidance)
                    
                    if hasattr(res, 'content') and hasattr(res.content, 'questions'):
                        questions = [q.model_dump() if hasattr(q, 'model_dump') else q for q in res.content.questions]
                    else:
                        questions = []
                except Exception as e:
                    logger.error(f"Quiz generation failed: {e}")
                    questions = []

            # Content-grounded fallback: never hand back an empty quiz when we
            # actually have the material text (e.g. a transient LLM outage).
            used_fallback = False
            if not questions and content:
                logger.warning(
                    f"Quiz LLM produced no questions for '{title}' — using offline template fallback."
                )
                questions = self._template_quiz_from_content(content, title, num_questions)
                used_fallback = bool(questions)

            return {
                'material_title': title,
                'questions': questions,
                'num_questions': len(questions),
                'fallback': used_fallback,
                'success': True
            }
        except Exception as e:
            logger.error(f"Quiz generation failed for node {node_id}: {e}")
            return {'material_title': title, 'questions': [], 'num_questions': 0, 'success': False}

    @staticmethod
    def _coerce_exercise(res: Any) -> Optional[Dict[str, Any]]:
        """Normalize a generator result into a flat exercise dict. The LLM
        occasionally wraps the object (e.g. {"exercise": {title, problem, …}}); unwrap
        that so the frontend always sees flat title/problem/solution fields."""
        c = getattr(res, 'content', None)
        if c is None:
            return None
        if hasattr(c, 'model_dump'):
            c = c.model_dump()
        elif not isinstance(c, dict):
            c = getattr(c, '__dict__', {}) or {}
        if isinstance(c, dict) and len(c) == 1:
            inner = next(iter(c.values()))
            if isinstance(inner, dict) and ('problem' in inner or 'title' in inner):
                c = inner
        return c if isinstance(c, dict) and c else None

    @staticmethod
    def _exercise_variation(i: int, n: int, base: Optional[str] = None) -> str:
        """Per-exercise guidance so a batch of N exercises is DISTINCT and escalates
        in difficulty (instead of N near-identical shallow items from N identical calls)."""
        levels = [
            "introductory: a single, direct application of one concept",
            "intermediate: combine two or more concepts in a multi-step problem",
            "advanced: a realistic scenario requiring trade-off analysis and justified choices",
        ]
        lvl = levels[min(i, len(levels) - 1)]
        g = (f"This is exercise {i + 1} of {n}. Make it DISTINCT from the others — a different "
             f"scenario/angle with no repeated wording — and target {lvl}. Require concrete, "
             f"multi-step reasoning grounded in the source material.")
        if base and base.strip():
            g += f" Additional instruction: {base.strip()}"
        return g

    async def generate_exercises(
        self,
        node_id: Union[int, List[int]],
        num_exercises: int = 3,
        band_override: Optional[str] = None,
        guidance: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Generate practice exercises for a node using ContentGenerator.
        Aligned with Use Case: 'Complete Quizzes & Exercises'.
        """
        try:
            if isinstance(node_id, list):
                contents = []
                band = 'procedural'
                for nid in node_id:
                    node = self.get_material(nid)
                    if node and node.get('content'):
                        contents.append(node.get('content', ''))
                content = "\n\n---\n\n".join(contents)
            else:
                node = self.get_material(node_id)
                content = node.get('content', '') if node else ''
                band = node.get('metadata', {}).get('resonance_band', 'procedural') if node else 'procedural'

            # Explicit band override (e.g. "make it more profound/harder") wins.
            if band_override:
                band = band_override

            if not content:
                return self.tuner.generate_exercises(node_id[0] if isinstance(node_id, list) else node_id, num_exercises=num_exercises)
            
            exercises = []
            for i in range(num_exercises):
                ex_guidance = self._exercise_variation(i, num_exercises, guidance)
                try:
                    res = await self.generator.generate_exercise(content, band=band, guidance=ex_guidance)
                    ex = self._coerce_exercise(res)
                    if ex:
                        exercises.append(ex)
                except Exception as e:
                    logger.error(f"Exercise {i+1}/{num_exercises} generation failed: {e}")
                    continue

            # Content-grounded fallback: never return an empty set when we have text.
            if not exercises and content:
                logger.warning(
                    f"Exercise LLM produced nothing for node {node_id} — using offline template fallback."
                )
                title = ""
                if isinstance(node_id, int):
                    nd = self.get_material(node_id)
                    title = nd.get('metadata', {}).get('title', '') if nd else ''
                exercises = self._template_exercises_from_content(content, title, num_exercises)

            return exercises
        except Exception as e:
            logger.error(f"Exercise generation failed for node {node_id}: {e}")
            return []

    def _build_edge_context(self, edges: List[tuple]) -> tuple[str, str, str]:
        """
        Build relationship-focused content from a list of (source, target) edges.

        Returns (content, title, band) where content frames the RELATIONSHIP
        between the connected concepts so the LLM generates questions about how
        the concepts connect/depend on each other, not just each concept alone.
        """
        blocks: List[str] = []
        pair_titles: List[str] = []
        bands: List[str] = []

        for source, target in edges:
            src = self.get_material(source)
            tgt = self.get_material(target)
            src_title = (src.get('metadata', {}) or {}).get('section_title',
                         (src.get('metadata', {}) or {}).get('title', f"Concept {source}")) if src else f"Concept {source}"
            tgt_title = (tgt.get('metadata', {}) or {}).get('section_title',
                         (tgt.get('metadata', {}) or {}).get('title', f"Concept {target}")) if tgt else f"Concept {target}"
            src_text = src.get('content', '') if src else ''
            tgt_text = tgt.get('content', '') if tgt else ''

            if src:
                bands.append((src.get('metadata', {}) or {}).get('resonance_band', 'analytical'))

            pair_titles.append(f"{src_title} ↔ {tgt_title}")
            blocks.append(
                f"### Relationship: \"{src_title}\" → \"{tgt_title}\"\n\n"
                f"CONCEPT A — {src_title}:\n{src_text}\n\n"
                f"CONCEPT B — {tgt_title}:\n{tgt_text}"
            )

        framing = (
            "\n\n---\nINSTRUCTION: Generate questions that specifically test the "
            "LEARNER'S understanding of how these concepts RELATE to, depend on, "
            "build upon, or connect with each other. Focus on the relationship/"
            "prerequisite link, not on each concept in isolation."
        )
        content = "\n\n---\n\n".join(blocks) + framing
        title = " | ".join(pair_titles) if pair_titles else "Concept Relationships"
        # Relationship questions are inherently analytical
        band = 'analytical'
        return content, title, band

    async def generate_quiz_from_edges(
        self,
        edges: List[tuple],
        num_questions: int = 5,
    ) -> Dict[str, Any]:
        """Generate a relationship-focused quiz from selected graph edges."""
        title = "Concept Relationships"
        try:
            content, title, band = self._build_edge_context(edges)
            if not content.strip():
                return {'material_title': title, 'questions': [], 'num_questions': 0, 'success': False,
                        'error': 'No content found for the selected edges.'}
            questions: List[Any] = []
            try:
                res = await self.generator.generate_quiz(content, band, num_questions=num_questions)
                if hasattr(res, 'content') and hasattr(res.content, 'questions'):
                    questions = [q.model_dump() if hasattr(q, 'model_dump') else q for q in res.content.questions]
            except Exception as e:
                logger.error(f"Edge quiz generation failed: {e}")
                questions = []
            return {'material_title': title, 'questions': questions,
                    'num_questions': len(questions), 'success': True, 'mode': 'relationship'}
        except Exception as e:
            logger.error(f"generate_quiz_from_edges failed: {e}")
            return {'material_title': title, 'questions': [], 'num_questions': 0, 'success': False, 'error': str(e)}

    async def generate_exercises_from_edges(
        self,
        edges: List[tuple],
        num_exercises: int = 3,
    ) -> List[Dict[str, Any]]:
        """Generate relationship-focused exercises from selected graph edges."""
        try:
            content, _title, band = self._build_edge_context(edges)
            if not content.strip():
                return []
            exercises: List[Dict[str, Any]] = []
            for i in range(num_exercises):
                try:
                    res = await self.generator.generate_exercise(content, band=band, guidance=self._exercise_variation(i, num_exercises))
                    ex = self._coerce_exercise(res)
                    if ex:
                        exercises.append(ex)
                except Exception as e:
                    logger.error(f"Edge exercise {i+1}/{num_exercises} failed: {e}")
                    continue
            return exercises
        except Exception as e:
            logger.error(f"generate_exercises_from_edges failed: {e}")
            return []

    def _build_combined_context(self, node_ids: List[int], edges: List[tuple]) -> tuple[str, str, str]:
        """Merge selected concepts (nodes) AND their relationships (edges) into one
        generation context, so a single quiz/exercise covers both. Returns
        (content, title, band)."""
        node_blocks: List[str] = []
        node_titles: List[str] = []
        node_bands: List[str] = []
        for nid in node_ids or []:
            node = self.get_material(nid)
            if node and node.get('content'):
                meta = node.get('metadata', {}) or {}
                t = meta.get('section_title') or meta.get('title') or f"Concept {nid}"
                node_blocks.append(f"### Concept: {t}\n\n{node.get('content', '')}")
                node_titles.append(t)
                node_bands.append(meta.get('resonance_band', 'applied'))
        edge_content, edge_title, edge_band = self._build_edge_context(edges) if edges else ("", "", "analytical")

        sections: List[str] = []
        if node_blocks:
            sections.append("CONCEPTS TO ASSESS:\n\n" + "\n\n---\n\n".join(node_blocks))
        if edge_content.strip():
            sections.append("RELATIONSHIPS TO ASSESS:\n\n" + edge_content)
        if not sections:
            return "", (" | ".join(node_titles) or "Selection"), "applied"
        content = "\n\n========\n\n".join(sections) + (
            "\n\n---\nINSTRUCTION: Generate content that tests BOTH the individual concepts "
            "AND how they relate to / depend on / build upon each other."
        )
        band = edge_band if edges else (node_bands[0] if node_bands else 'applied')
        title = " | ".join([t for t in (node_titles + ([edge_title] if edge_title else [])) if t]) or "Concepts & Relationships"
        return content, title, band

    async def generate_quiz_from_nodes_and_edges(
        self,
        node_ids: List[int],
        edges: List[tuple],
        num_questions: int = 5,
    ) -> Dict[str, Any]:
        """Quiz from the teacher's combined graph selection (concepts + relationships)."""
        title = "Concepts & Relationships"
        try:
            content, title, band = self._build_combined_context(node_ids, edges)
            if not content.strip():
                return {'material_title': title, 'questions': [], 'num_questions': 0, 'success': False,
                        'error': 'No content found for the selected nodes/edges.'}
            questions: List[Any] = []
            res = await self.generator.generate_quiz(content, band, num_questions=num_questions)
            if hasattr(res, 'content') and hasattr(res.content, 'questions'):
                questions = [q.model_dump() if hasattr(q, 'model_dump') else q for q in res.content.questions]
            return {'material_title': title, 'questions': questions, 'num_questions': len(questions),
                    'success': True, 'mode': 'combined'}
        except Exception as e:
            logger.error(f"generate_quiz_from_nodes_and_edges failed: {e}")
            return {'material_title': title, 'questions': [], 'num_questions': 0, 'success': False, 'error': str(e)}

    async def generate_exercises_from_nodes_and_edges(
        self,
        node_ids: List[int],
        edges: List[tuple],
        num_exercises: int = 3,
    ) -> List[Dict[str, Any]]:
        """Exercises from the teacher's combined graph selection (concepts + relationships)."""
        try:
            content, _title, band = self._build_combined_context(node_ids, edges)
            if not content.strip():
                return []
            exercises: List[Dict[str, Any]] = []
            for i in range(num_exercises):
                try:
                    res = await self.generator.generate_exercise(content, band=band, guidance=self._exercise_variation(i, num_exercises))
                    ex = self._coerce_exercise(res)
                    if ex:
                        exercises.append(ex)
                except Exception as e:
                    logger.error(f"Combined exercise {i+1}/{num_exercises} failed: {e}")
                    continue
            return exercises
        except Exception as e:
            logger.error(f"generate_exercises_from_nodes_and_edges failed: {e}")
            return []

    def generate_teacher_insights(
        self,
        all_results: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generate aggregated insights from student results."""
        return self.tuner.generate_teacher_insights(all_results)

    # =========================================================================
    # GRAPH ANALYTICS & VISUALIZATION
    # =========================================================================
    
    def get_resonance_insights(self, node_id: int) -> Dict[str, Any]:
        """Get detailed resonance analysis for a specific node."""
        try:
            node_info = self.graph.get_node_metadata(node_id) or {}
            connections = self.graph.get_node_connections(node_id)
            
            strong_connections = sum(
                1 for c in connections 
                if c.get('strength', 0) > 0.7
            )
            
            resonant_nodes = []
            for conn in connections:
                target_id = conn.get('target')
                if target_id is not None:
                    target_metadata = self.graph.get_node_metadata(target_id) or {}
                    resonant_nodes.append({
                        'id': target_id,
                        'content_type': target_metadata.get('content_type', 'unknown'),
                        'strength': conn.get('strength', 0)
                    })
            
            resonant_nodes.sort(key=lambda x: x['strength'], reverse=True)
            
            return {
                'success': True,
                'insights': {
                    'node_info': node_info,
                    'resonance_insights': {
                        'total_connections': len(connections),
                        'strong_connections': strong_connections,
                        'resonant_nodes': resonant_nodes[:10]  # Top 10
                    }
                }
            }
        except Exception as e:
            logger.error(f"Failed to get resonance insights: {e}")
            return {'success': False, 'error': str(e)}

    def get_central_materials(self, top_k: int = 10) -> List[Dict[str, Any]]:
        """Get the most central (influential) materials in the graph."""
        nodes = self.graph.get_central_nodes(top_k=top_k)
        results = []
        for nid, centrality_score in nodes:
            node = self.graph.get_node(nid)
            results.append({
                'node_id': nid,
                'metadata': node.get('metadata', {}),
                'centrality_score': centrality_score
            })
        return results

    def visualize_resonance_network(
        self, 
        center_node_id: int, 
        hops: int = 1
    ) -> Dict[str, Any]:
        """
        Produce structured JSON for force-directed graph visualization.
        
        Args:
            center_node_id: Central node for the visualization
            hops: Number of hops to include from center
            
        Returns:
            Dict with nodes, links, and statistics for visualization
        """
        try:
            field_indices = self.graph.get_field(center_node_id, hops=hops)
            
            nodes = []
            links = []
            
            for node_id in field_indices:
                node_data = self.graph.get_node(node_id)
                meta = node_data.get('metadata', {})
                nodes.append({
                    "id": str(node_id),
                    "title": meta.get('title', f"Node {node_id}"),
                    "type": node_data.get('type', 'content'),
                    "resonance_load": float(
                        self.graph.graph.degree(node_id, weight='strength')
                    ),
                    "is_center": node_id == center_node_id
                })
                
                for neighbor in self.graph.graph.neighbors(node_id):
                    if neighbor in field_indices:
                        edge_data = self.graph.graph.edges[node_id, neighbor]
                        links.append({
                            "source": str(node_id),
                            "target": str(neighbor),
                            "strength": edge_data['strength'],
                            "type": edge_data.get('resonance_type', 'semantic')
                        })
            
            avg_resonance = (
                sum(l['strength'] for l in links) / len(links) 
                if links else 0.0
            )
            
            return {
                "success": True,
                "data": {
                    "field_nodes": nodes,
                    "connections": links,
                    "center": str(center_node_id),
                    "metrics": {
                        "nodes_count": len(nodes),
                        "links_count": len(links),
                        "avg_strength": avg_resonance,
                        "field_radius": hops
                    }
                }
            }
        except Exception as e:
            logger.error(f"Failed to visualize network: {e}")
            return {"success": False, "error": str(e)}

    # =========================================================================
    # PERSISTENCE & STATE MANAGEMENT
    # =========================================================================
    
    def sync_graph(self, limit: Optional[int] = None) -> int:
        """
        Populate ResonanceGraph from VectorDBManager records.
        Useful for restoring graph state after engine restart.
        
        Args:
            limit: Optional limit on number of records to sync
            
        Returns:
            Number of nodes synced
        """
        logger.info(f"Syncing graph from vector database...")
        
        try:
            table = self.vector_db.open_table(self.vector_db.table_name)
            df = table.to_pandas()
            
            if limit:
                df = df.head(limit)
                
            count = 0
            for _, row in df.iterrows():
                sig = row.get("resonance_signature", {})
                if isinstance(sig, str) and sig.strip():
                    try:
                        import json
                        sig = json.loads(sig)
                    except Exception:
                        sig = {}
                
                if not isinstance(sig, dict):
                    sig = {}

                if not sig and "vector" in row:
                    sig = {
                        "embedding": row["vector"],
                        "frequency_profile": self.encoder._simple_frequency_profile(
                            row["vector"], 
                            self.encoder.num_frequency_bands
                        ),
                        "timestamp": row.get("created_at"),
                        "content_type": row.get("meta_content_type", "theory"),
                        "metadata": {
                            k.replace("meta_", ""): v 
                            for k, v in row.items() 
                            if isinstance(k, str) and k.startswith("meta_")
                        }
                    }
                
                sig["embedding"] = row["vector"]
                
                # Convert node_id to int if it was stored as string
                node_id = row['id']
                if isinstance(node_id, str) and node_id.isdigit():
                    node_id = int(node_id)
                
                self.graph.add_node(
                    sig,
                    self.encoder.resonance_calculator,
                    auto_connect=True
                )
                count += 1
                
            logger.info(f"[OK] Synced {count} nodes to resonance graph")
            return count
            
        except Exception as e:
            logger.error(f"Failed to sync graph: {e}")
            return 0

    def save(self, directory: str) -> bool:
        """
        Save engine state (graph) to directory.
        
        Args:
            directory: Directory path to save to
            
        Returns:
            bool: Success status
        """
        try:
            dir_path = Path(directory)
            self.graph.save(dir_path)
            
            logger.info(f"[OK] Engine saved to {directory}")
            return True
        except Exception as e:
            logger.error(f"Failed to save engine: {e}")
            return False
    def tag_nodes(self, node_ids: List[str], room_id: str) -> bool:
        """
        Tags specific nodes with a room ID for sharing.
        
        Args:
            node_ids: List of node IDs to tag
            room_id: The ID of the room to share with
            
        Returns:
            bool: Success status
        """
        try:
            for node_id in node_ids:
                try:
                    # ResonanceGraph uses integer indices as IDs internally
                    nid = int(node_id)
                    if 0 <= nid < len(self.graph.metadata):
                        meta = self.graph.metadata[nid]
                        if 'rooms' not in meta:
                            meta['rooms'] = []
                        if room_id not in meta['rooms']:
                            meta['rooms'].append(room_id)
                        
                        # Also update the NetworkX cache if it exists for real-time consistency
                        if nid in self.graph._nx_graph.nodes:
                            self.graph._nx_graph.nodes[nid]['metadata'] = meta
                except (ValueError, TypeError):
                    logger.warning(f"Invalid node_id format: {node_id}")
                    continue
            
            logger.info(f"[OK] Tagged {len(node_ids)} nodes with room_id: {room_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to tag nodes: {e}")
            return False

    def load(self, directory: str) -> bool:
        """
        Load engine state (graph) from directory.
        
        Args:
            directory: Directory path to load from
            
        Returns:
            bool: Success status
        """
        try:
            dir_path = Path(directory)
            if not dir_path.exists():
                logger.warning(f"Engine directory not found: {dir_path}")
                return False
                
            self.graph = ResonanceGraph.load(dir_path)
            logger.info(f"[OK] Engine loaded from {directory}")
            return True
        except Exception as e:
            logger.error(f"Failed to load engine: {e}")
            return False
     
    def reset(self) -> None:
        """Reset graph and tuner while preserving encoder configuration."""
        self.graph = ResonanceGraph(threshold=self.graph_threshold)
        self.tuner = ResonanceTuner(encoder=self.encoder, graph=self.graph)
        logger.info("[OK] Engine reset (graph cleared)")

    # =========================================================================
    # STATUS & METRICS
    # =========================================================================
     
    def get_status(self) -> Dict[str, Any]:
        """Get comprehensive engine status and performance metrics."""
        graph_stats = self.graph.get_statistics()
        
        return {
            'status': 'running',
            'components': {
                'encoder': 'ready',
                'graph': 'ready',
                'tuner': 'ready',
                'vector_db': 'ready'
            },
            'configuration': {
                'text_model': self.text_model_name,
                'resonance_dim': self.resonance_dim,
                'frequency_dim': self.frequency_dim,
                'graph_threshold': self.graph_threshold,
                'device': self.device
            },
            'performance_metrics': {
                'graph_nodes': graph_stats.get('nodes', 0),
                'graph_edges': graph_stats.get('edges', 0),
                'graph_density': graph_stats.get('density', 0.0),
                'avg_resonance': graph_stats.get('avg_degree', 0.0),
                'content_processed': graph_stats.get('nodes', 0),
                'vector_db_size': getattr(self.vector_db, 'count', lambda: 0)()
            },
            'statistics': {
                'num_nodes': graph_stats.get('nodes', 0),
                'num_edges': graph_stats.get('edges', 0)
            }
        }
    
    def get_engine_status(self) -> Dict[str, Any]:
        """Alias for get_status() for backwards compatibility."""
        return self.get_status()
    
    def get_graph_statistics(self) -> Dict[str, Any]:
        """Get graph-specific statistics."""
        return self.graph.get_statistics()

    # =========================================================================
    # AGENTIC CHAT & REASONING
    # =========================================================================

    async def chat(self, message: str, student_id: Optional[str] = None, room_id: Optional[str] = None, node_ids: Optional[str] = None) -> Dict[str, Any]:
        """
        Interactive pedagogical chat using the ReAct orchestrator.
        Automatically updates student mastery if student_id is provided.
        """
        try:
            self._active_room_id = room_id
            original_message = message

            # ── Phase 2.3: cheap path — semantic cache + no-LLM intent routing ──
            # Only for general questions (no pinned context files). Complex queries
            # and pinned-context queries fall through to the full ReAct agent.
            # All cache ops are best-effort and must never break routing.
            if not node_ids:
                # Query embedding for the semantic cache (raw 768-d vector, not a signature).
                q_emb = None
                try:
                    if getattr(self.encoder, "text_model", None) is not None:
                        q_emb = np.asarray(self.encoder.text_model.encode(original_message),
                                           dtype=np.float32).ravel()
                except Exception:
                    q_emb = None

                if q_emb is not None:
                    try:
                        cached = self.query_cache.get(q_emb)
                    except Exception:
                        cached = None
                    if cached is not None:
                        return {**cached, "cached": True, "timestamp": datetime.now().isoformat()}

                try:
                    routed = self.intent_router.answer(original_message, self, room_id=room_id)
                except Exception:
                    routed = None
                if routed is not None:
                    result = {
                        "success": True,
                        "response": routed["response"],
                        "nodes_referenced": routed.get("nodes_referenced", []),
                        "mastery_update": None,
                        "routing": routed.get("intent"),
                        "llm_used": False,
                        "timestamp": datetime.now().isoformat(),
                    }
                    if q_emb is not None:
                        try:
                            self.query_cache.put(q_emb, result)
                        except Exception:
                            pass
                    return result

            # Context ingestion from selected nodes
            if node_ids:
                allowed_ids = [str(n).strip() for n in node_ids.split(',') if n.strip()]
                context_texts = []
                for nid in allowed_ids:
                    try:
                        node_data = self.graph.get_node(int(nid))
                        if node_data and 'content' in node_data:
                            context_texts.append(node_data['content'])
                    except ValueError:
                        pass
                
                if context_texts:
                    context_block = "\n\n---\n\n".join(context_texts)
                    message = f"Please use the following context from the selected files to answer the user's question:\n\n{context_block}\n\nUser Question: {message}"
                    
            # Detect if the session/graph contains visual sources (either from selected nodes or globally in the graph)
            has_visuals = False
            if node_ids:
                allowed_ids = [str(n).strip() for n in node_ids.split(',') if n.strip()]
                for nid in allowed_ids:
                    try:
                        node_data = self.graph.get_node(int(nid))
                        if node_data:
                            meta = node_data.get('metadata', {})
                            if meta.get('source_type') == 'visual' or node_data.get('source_type') == 'visual':
                                has_visuals = True
                                break
                    except ValueError:
                        pass
            else:
                for node_id, data in self.graph.graph.nodes(data=True):
                    meta = data.get('metadata', {})
                    if meta.get('source_type') == 'visual' or data.get('source_type') == 'visual':
                        has_visuals = True
                        break

            # We use a context capture to track which nodes the agent actually looked at
            self.orchestrator.memory = [] # Reset memory for fresh reasoning
            response = await self.orchestrator.reason(message, has_visuals=has_visuals)
            
            # Extract nodes from the agent's memory (where tool results are stored)
            nodes_referenced = []
            for item in self.orchestrator.memory:
                if "GRAPH_RESULTS" in item.get("content", ""):
                    # Parse node IDs from "Node X: ..."
                    matches = re.findall(r"Node (\d+):", item["content"])
                    nodes_referenced.extend([int(m) for m in matches])
            
            # Remove duplicates
            nodes_referenced = list(set(nodes_referenced))
            
            # If student_id is provided, update mastery for the primary node found
            mastery_update = None
            if student_id and nodes_referenced:
                # Use the first node as primary focus
                primary_node = nodes_referenced[0]
                # Calculate resonance of the student's message with this node
                node_data = self.graph.get_node(primary_node)
                if node_data:
                    res = self.encoder.calculate_resonance(
                        self.encoder.encode_text(message),
                        node_data.get('signature', node_data)
                    )
                    mastery_update = self.mastery.update_student_progress(
                        student_id, str(primary_node), res['strength']
                    )

            return {
                "success": True,
                "response": response.get("result", ""),
                "nodes_referenced": nodes_referenced,
                "mastery_update": mastery_update,
                "orchestration_trace": self.orchestrator.memory,
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Chat failed: {e}")
            return {"success": False, "error": str(e)}

    async def get_student_roadmap(self, student_id: str) -> Dict[str, Any]:
        """
        Generates a personalized roadmap for a student.
        Merges graph nodes with student mastery levels.
        """
        try:
            # 1. Fetch student mastery from Supabase
            mastery_data = self.mastery.get_student_roadmap(student_id)
            mastery_map = {
                str(m['node_id']): m['mastery_score'] 
                for m in mastery_data.get('mastery', [])
            }
            
            # 2. Get all nodes from the graph
            all_nodes = self.graph.graph.nodes(data=True)
            
            nodes = []
            for node_id, data in all_nodes:
                meta = data.get('metadata', {})
                mastery = mastery_map.get(str(node_id), 0.0)
                
                # Assign status based on mastery
                status = "unlocked"
                if mastery > 0.8:
                    status = "mastered"
                elif mastery > 0.4:
                    status = "in_progress"
                
                nodes.append({
                    "id": str(node_id),
                    "title": meta.get('title', f"Node {node_id}"),
                    "type": data.get('type', 'theory'),
                    "mastery": mastery,
                    "status": status,
                    "resonance_load": float(self.graph.graph.degree(node_id, weight='strength'))
                })
                
            # 3. Get links (edges)
            links = []
            for u, v, d in self.graph.graph.edges(data=True):
                links.append({
                    "source": str(u),
                    "target": str(v),
                    "strength": float(d.get('strength', 0.0))
                })
                
            return {
                "success": True,
                "student_id": student_id,
                "roadmap": {
                    "nodes": nodes,
                    "links": links,
                    "stats": {
                        "total_concepts": len(nodes),
                        "mastered": sum(1 for n in nodes if n['status'] == "mastered"),
                        "in_progress": sum(1 for n in nodes if n['status'] == "in_progress")
                    }
                }
            }
        except Exception as e:
            logger.error(f"Failed to generate student roadmap: {e}")
            return {"success": False, "error": str(e)}

    # --- Agent Tool Implementations ---
    
    async def _agent_tool_search_graph(self, query: str) -> str:
        """Real tool for agent to search the graph."""
        results = self.query(query, top_k=10)
        if not results:
            return "No relevant concepts found in the current graph."
        
        formatted = []
        active_room = getattr(self, '_active_room_id', None)
        
        for r in results:
            node_id_raw = r.get('node_id')
            if node_id_raw is None:
                continue
            node_id = int(node_id_raw)
            
            # Filter by room_id if set
            if active_room:
                node_data = self.graph.get_node(node_id)
                meta = node_data.get('metadata', {}) if node_data else {}
                shared_rooms = meta.get('rooms', [])
                if active_room not in shared_rooms:
                    continue
                    
            connections = self.graph.get_node_connections(node_id)
            formatted.append(f"Node {node_id}: {r.get('text', '')[:100]}... Connections: {len(connections)}")
            
            if len(formatted) >= 3:
                break
                
        if not formatted:
            return "No relevant concepts found accessible in this class."
            
        return "GRAPH_RESULTS: " + " | ".join(formatted)

    async def _agent_tool_synthesize_lesson(self, concept: str, evidence: List[str]) -> Dict[str, Any]:
        """Real tool for agent to generate a lesson."""
        # Find best matching node for context
        results = self.query(concept, top_k=1)
        node_id = int(results[0]['node_id']) if results else 0
        return await self.generate_quiz(node_id, num_questions=3)

    async def _agent_tool_visual_analyze(self, image_url: str) -> str:
        """Real tool for agent to analyze an image/diagram and generate a LaTeX description."""
        logger.info(f"VisualAnalyze tool called for URL: {image_url}")
        
        try:
            import base64
            import httpx
            
            # 1. Download or load the image bytes
            if image_url.startswith("http://") or image_url.startswith("https://"):
                async with httpx.AsyncClient() as client:
                    resp = await client.get(image_url, timeout=15.0)
                    resp.raise_for_status()
                    image_bytes = resp.content
            elif os.path.exists(image_url):
                with open(image_url, "rb") as f:
                    image_bytes = f.read()
            elif image_url.startswith("data:image/"):
                # Handle data URI
                header, encoded = image_url.split(",", 1)
                image_bytes = base64.b64decode(encoded)
            else:
                # If it's a relative path, try to resolve it from the workspace
                resolved_path = os.path.join(os.getcwd(), image_url)
                if os.path.exists(resolved_path):
                    with open(resolved_path, "rb") as f:
                        image_bytes = f.read()
                else:
                    return f"Error: Image path '{image_url}' could not be resolved or downloaded."

            # Determine media type (default to image/jpeg)
            media_type = "image/jpeg"
            if image_url.lower().endswith(".png") or "image/png" in image_url:
                media_type = "image/png"
            elif image_url.lower().endswith(".gif") or "image/gif" in image_url:
                media_type = "image/gif"
            elif image_url.lower().endswith(".webp") or "image/webp" in image_url:
                media_type = "image/webp"

            base64_image = base64.b64encode(image_bytes).decode('utf-8')

            # 2. Call the generator with multimodal prompt
            prompt = (
                "Please analyze the educational diagram or image provided. "
                "Return a detailed LaTeX/Pedagogical description containing any mathematical formulas, "
                "labels, and structural relationships shown in the image."
            )
            
            messages = [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": base64_image
                            }
                        },
                        {
                            "type": "text",
                            "text": prompt
                        }
                    ]
                }
            ]
            
            # Use the active provider from the generator
            provider_name = self.generator._primary_provider
            provider = self.generator._providers.get(provider_name)
            
            if not provider:
                return "Error: No active LLM provider found to process image."
                
            response = await provider.generate(messages)
            content = response.get('content', '')
            
            return f"VISION_RESULTS: {content}"
            
        except Exception as e:
            logger.error(f"Visual analysis failed: {e}")
            return f"Error analyzing visual: {str(e)}"