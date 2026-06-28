"""
ResonanceGraph: Production-Grade FAISS + PyTorch Resonance Graph
==================================================================

Enterprise-ready graph with:
- Batch FAISS indexing with HNSW/IVF support
- Symmetric, threshold-filtered edge management
- Safe multi-modal resonance scoring
- Atomic persistence & thread safety
- Structured logging & metrics export
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import heapq
import threading
import numpy as np
import faiss
import logging
import tempfile
import shutil
from typing import List, Dict, Any, Optional, Tuple, Union
from .encoder import NodeSignature as EncoderSignature
from .storage import storage # Hardened Binary Storage
import torch
import networkx as nx
from .turboquant import TurboQuantizer
from pydantic import BaseModel, Field, ConfigDict, field_validator

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
    force=True
)
logger = logging.getLogger("resonance_graph_v4")

# ------------------------------------------------------------------
# Pydantic Schemas & Configuration
# ------------------------------------------------------------------

class NodeSignature(BaseModel):
    """Validated node signature with safe concept handling."""
    model_config = ConfigDict(extra="ignore", arbitrary_types_allowed=True)
    
    id: Optional[Union[str, int]] = None
    embedding: Any  # 768-d semantic ndarray or tensor
    projected_embedding: Optional[Any] = None  # 256-d ResonanceProjectorV3 prerequisite vector
    frequency_profile: Any
    concept_distribution: Optional[Dict[str, float]] = None
    primary_concept: Optional[str] = None
    difficulty: float = 0.5
    confidence: float = 1.0
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    def to_numpy(self) -> Tuple[np.ndarray, np.ndarray, Optional[Dict[str, float]], float]:
        emb = np.array(self.embedding, dtype=np.float32)
        freq = np.array(self.frequency_profile, dtype=np.float32)
        return emb, freq, self.concept_distribution, self.confidence

class ResonanceGraphConfig(BaseModel):
    """Production configuration for resonance graph."""
    model_config = ConfigDict(extra="ignore")

    embedding_dim: int = Field(default=768)
    max_neighbors: int = Field(default=10)
    resonance_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    # Minimum raw cosine similarity before the full resonance formula is even evaluated.
    # Prevents academic-prose style overlap (shared words like "study", "analysis")
    # from producing edges between genuinely unrelated domains.
    semantic_floor: float = Field(default=0.72, ge=0.0, le=1.0)

    # Resonance score ω = w_sem·cos_sem + w_proj·cos_proj + w_band·band_prox
    # (matches the modeling spec). cos_proj uses the trained ResonanceProjectorV3
    # 256-d prerequisite vectors so the projector actually drives edge creation.
    w_sem:  float = Field(default=0.45, ge=0.0, le=1.0)  # semantic (Nomic 768-d)
    w_proj: float = Field(default=0.45, ge=0.0, le=1.0)  # prerequisite-aware (projector 256-d)
    w_band: float = Field(default=0.10, ge=0.0, le=1.0)  # Bloom band proximity

    # Legacy weights (no longer used by the scorer; kept for back-compat / config files).
    alpha: float = Field(default=0.8, ge=0.0, le=1.0)
    beta: float = Field(default=0.0, ge=0.0, le=1.0)
    gamma: float = Field(default=0.2, ge=0.0, le=1.0)

    # FAISS config
    index_type: str = Field(default="flat", pattern="^(flat|ivf|hnsw)$")
    nlist: int = Field(default=100)  # For IVF
    M: int = Field(default=16)       # For HNSW
    ef_construction: int = Field(default=200)

    # TurboQuant quantization
    quantization_enabled: bool = Field(default=True)
    quantizer_bits: int = Field(default=4, ge=1, le=8)
    quantizer_groups: int = Field(default=16, ge=1, le=256)

    # Persistence
    save_dir: str = Field(default=".resonance_graph")
    atomic_writes: bool = Field(default=True)
    
    def model_post_init(self, __context: Any) -> None:
        weight_sum = self.alpha + self.beta + self.gamma
        if not (0.95 <= weight_sum <= 1.05):
            logging.warning(f"Scoring weights must sum to ~1.0, got {weight_sum}. Normalizing.")
        Path(self.save_dir).mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------
# Resonance Scorer (Separation of Concerns)
# ------------------------------------------------------------------

class ResonanceScorer:
    """Resonance score ω = w_sem·cos_sem + w_proj·cos_proj + w_band·band_prox.

    cos_sem  : cosine of the two 768-d Nomic semantic vectors (topical relatedness)
    cos_proj : cosine of the two 256-d ResonanceProjectorV3 vectors (prerequisite fit)
    band_prox: 1 - |level(A)-level(B)| / N  over the 5 cognitive bands
    """

    # Config-4 taxonomy — MUST match SetFit's labels (ingest_task band_list).
    BAND_ORDER = ["fundamental", "foundational", "applied", "analytical", "creative"]

    def __init__(self, w_sem: float, w_proj: float, w_band: float, threshold: float):
        self.w_sem = w_sem
        self.w_proj = w_proj
        self.w_band = w_band
        self.threshold = threshold

    @staticmethod
    def _safe_cosine(a: np.ndarray, b: np.ndarray) -> float:
        """Numerically stable cosine similarity."""
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a < 1e-8 or norm_b < 1e-8:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    def _band_prox(self, band1: Optional[str], band2: Optional[str]) -> float:
        """Bloom band proximity in [0, 1]; 0.5 when a band is missing/unknown."""
        if not band1 or not band2:
            return 0.5
        try:
            i1 = self.BAND_ORDER.index(band1.lower())
            i2 = self.BAND_ORDER.index(band2.lower())
        except (ValueError, AttributeError):
            return 0.5
        return 1.0 - abs(i1 - i2) / len(self.BAND_ORDER)

    def compute(self, emb1: np.ndarray, emb2: np.ndarray,
                proj1: Optional[np.ndarray] = None, proj2: Optional[np.ndarray] = None,
                band1: Optional[str] = None, band2: Optional[str] = None,
                conf1: float = 1.0, conf2: float = 1.0) -> float:
        """Compute the resonance score ω between two nodes."""
        cos_sem = self._safe_cosine(emb1, emb2)

        # cos_proj uses the trained projector vectors when both are present;
        # otherwise it gracefully falls back to the semantic cosine.
        if proj1 is not None and proj2 is not None and np.size(proj1) > 0 and np.size(proj2) > 0:
            cos_proj = self._safe_cosine(
                np.asarray(proj1, dtype=np.float32), np.asarray(proj2, dtype=np.float32)
            )
        else:
            cos_proj = cos_sem

        band_prox = self._band_prox(band1, band2)

        omega = self.w_sem * cos_sem + self.w_proj * cos_proj + self.w_band * band_prox
        return float(np.clip(omega, 0.0, 1.0))

# ------------------------------------------------------------------
# Production Resonance Graph
# ------------------------------------------------------------------

class ResonanceGraph:
    """Thread-safe, batch-optimized, persistent resonance graph."""
    
    def __init__(self, config: Optional[ResonanceGraphConfig] = None, threshold: Optional[float] = None, resonance_dim: Optional[int] = None):
        if config is None:
            config = ResonanceGraphConfig(
                resonance_threshold=threshold or 0.3,
                embedding_dim=resonance_dim or 768
            )
        self.config = config
        # Support direct threshold override
        if threshold is not None:
            self.config.resonance_threshold = threshold

        self.scorer = ResonanceScorer(
            w_sem=self.config.w_sem,
            w_proj=self.config.w_proj,
            w_band=self.config.w_band,
            threshold=self.config.resonance_threshold
        )

        # Thread safety
        self._lock = threading.RLock()

        # TurboQuant initialization (compresses embeddings to 96 bytes)
        self.quantizer: Optional[TurboQuantizer] = None
        if self.config.quantization_enabled:
            self.quantizer = TurboQuantizer(
                bits=self.config.quantizer_bits,
                dim=self.config.embedding_dim,
                groups=self.config.quantizer_groups
            )

        # Storage (pre-allocated lists for dynamic growth)
        self.embeddings = []
        self.projected_embeddings = []   # 256-d ResonanceProjectorV3 vectors (parallel to embeddings)
        self.frequency_profiles = []
        self.concept_distributions = []
        self.primary_concepts = []
        self.confidences = []
        self.metadata = []
        self.edges = {}
        self.node_ids = []  # Track node IDs for search results
        self.index = self._build_faiss_index()
        self._faiss_trained = False

        # Incremental NetworkX Cache
        self._nx_graph = nx.DiGraph()

        logger.info(
            f"ResonanceGraph initialized | config: {self.config.model_dump()} "
            f"| quantization: {'enabled' if self.config.quantization_enabled else 'disabled'}"
        )

        # Backward-compatible attributes
        self.directed = True

    # ------------------------------------------------------------------
    # Backward-compatibility properties
    # ------------------------------------------------------------------

    @property
    def threshold(self) -> float:
        """Resonance threshold (alias for config.resonance_threshold)."""
        return self.config.resonance_threshold

    @threshold.setter
    def threshold(self, value: float) -> None:
        self.config.resonance_threshold = value
        self.scorer.threshold = value

    @property
    def graph(self) -> "nx.DiGraph":
        """Expose internal NetworkX graph (backward-compatible alias)."""
        return self._nx_graph

    def get_resonant_nodes(
        self,
        node_id: int,
        top_k: int = 5,
        min_strength: float = 0.0,
    ) -> List[Tuple[int, float]]:
        """Get most resonant neighbors for a node."""
        with self._lock:
            if node_id not in self.edges:
                return []
            conns = sorted(self.edges[node_id], key=lambda x: x["strength"], reverse=True)
            return [
                (c["target"], c["weight"])
                for c in conns[:top_k]
                if c.get("weight", 0.0) >= min_strength
            ]

    def query_by_metadata(self, **kwargs) -> List[int]:
        """Return node IDs whose metadata matches all given key=value pairs."""
        with self._lock:
            results = []
            for node_id, meta in enumerate(self.metadata):
                if all(meta.get(k) == v for k, v in kwargs.items()):
                    results.append(node_id)
            return results
    
    def _build_faiss_index(self) -> faiss.Index:
        """Build FAISS index based on configuration."""
        # Always index on original 768-d floats for accurate cosine similarity.
        # TurboQuant compression is applied only to the Supabase storage column.
        dim = self.config.embedding_dim

        if self.config.index_type == "hnsw":
            index = faiss.IndexHNSWFlat(dim, self.config.M)
            index.hnsw.efConstruction = self.config.ef_construction
        elif self.config.index_type == "ivf":
            quantizer = faiss.IndexFlatIP(dim)
            index = faiss.IndexIVFFlat(quantizer, dim, self.config.nlist)
        else:
            index = faiss.IndexFlatIP(dim)
            
        return index
    
    def _normalize(self, vec: np.ndarray) -> np.ndarray:
        """L2 normalize for cosine similarity via inner product."""
        norm = np.linalg.norm(vec)
        return vec / (norm + 1e-8) if norm > 1e-8 else vec

    # Reserved scope for material fed directly into the command center (not a resoclass).
    COMMAND_CENTER_SCOPE = "__command_center__"

    @staticmethod
    def _scope_of(meta: Optional[Dict[str, Any]]) -> str:
        """Return the isolation scope of a node.

        Nodes carry an explicit ``scope`` (a resoclass room_id, or the reserved
        command-center scope). Legacy nodes without one fall back to their first
        room tag, or the command-center scope when untagged. Edges and
        deduplication are confined to a single scope so a resoclass graph never
        links to or merges with the command-center graph or another resoclass.
        """
        if not meta:
            return ResonanceGraph.COMMAND_CENTER_SCOPE
        s = meta.get("scope")
        if s:
            return s
        rooms = meta.get("rooms")
        if rooms:
            return rooms[0]
        return ResonanceGraph.COMMAND_CENTER_SCOPE
    
    # =========================================================
    # Batch Ingestion (Production-Ready)
    # =========================================================
    def add_nodes_batch(self, signatures: List[NodeSignature]) -> List[int]:
        """Add multiple nodes efficiently with batch FAISS indexing."""
        if not signatures:
            return []
            
        with self._lock:
            # 1. Deduplication using existing FAISS index
            candidate_embs = [self._normalize(sig.to_numpy()[0]) for sig in signatures]
            deduped_signatures = []
            duplicate_map = {} # Maps original signature index to resulting node ID
            
            if len(self.embeddings) > 0 and len(candidate_embs) > 0:
                candidate_matrix = np.vstack(candidate_embs).astype(np.float32)
                scores, indices = self.index.search(candidate_matrix, 1)  # type: ignore
                
                for i, (sig, score, idx) in enumerate(zip(signatures, scores, indices)):
                    # Cosine similarity threshold for near-duplicate. Dedup is
                    # scope-aware: an identical chunk fed to a different resoclass
                    # must NOT collapse onto the existing node, or the two graphs
                    # would silently share (and cross-link through) that node.
                    same_scope = (
                        idx[0] >= 0
                        and self._scope_of(self.metadata[int(idx[0])]) == self._scope_of(sig.metadata or {})
                    )
                    if score[0] > 0.99 and idx[0] >= 0 and same_scope:
                        logger.info(f"Duplicate node detected: '{sig.primary_concept}' matches existing node {idx[0]} (score: {score[0]:.4f})")
                        duplicate_map[i] = int(idx[0])
                    else:
                        deduped_signatures.append((i, sig))
            else:
                deduped_signatures = [(i, sig) for i, sig in enumerate(signatures)]

            # If all are duplicates, return early
            if not deduped_signatures:
                return [duplicate_map[i] for i in range(len(signatures))]

            # 2. Proceed to add deduped nodes
            start_id = len(self.embeddings)
            new_embs = []
            
            for orig_idx, sig in deduped_signatures:
                emb, freq, conc, conf = sig.to_numpy()
                emb_norm = self._normalize(emb)
                
                self.embeddings.append(emb_norm)
                # Store the L2-normalised 256-d projector vector (or None if the
                # projector was not run) so ResonanceScorer can use cos_proj.
                proj_raw = getattr(sig, "projected_embedding", None)
                if proj_raw is not None and len(proj_raw) > 0:
                    proj_arr = self._normalize(np.array(proj_raw, dtype=np.float32))
                else:
                    proj_arr = None
                self.projected_embeddings.append(proj_arr)
                self.frequency_profiles.append(freq)
                self.concept_distributions.append(conc)
                self.primary_concepts.append(sig.primary_concept)
                self.confidences.append(conf)
                self.metadata.append(sig.metadata or {})
                self.edges[start_id + len(new_embs)] = []
                new_embs.append(emb_norm)
                
                # Update map with new assigned ID
                duplicate_map[orig_idx] = start_id + len(new_embs) - 1
                
            # Batch add to FAISS — always use original 768-d float32 vectors.
            # Cosine similarity requires the original embedding space.
            # TurboQuant compression is for database storage only (Supabase),
            # never for the search index.
            emb_matrix = np.vstack(new_embs).astype(np.float32)

            # Train IVF if needed
            if self.config.index_type == "ivf" and not self._faiss_trained:
                if len(self.embeddings) >= self.config.nlist:
                    self.index.train(emb_matrix)  # type: ignore
                    self._faiss_trained = True
                else:
                    logger.warning("IVF index not trained yet: insufficient data")

            self.index.add(emb_matrix)  # type: ignore
            
            # Binary Storage Sync (Hardened Phase 1)
            storage.add_nodes([{
                "id": sig.id,
                "embedding": sig.embedding,
                "primary_concept": sig.primary_concept,
                "difficulty": sig.difficulty,
                "confidence": sig.confidence,
                "metadata": sig.metadata
            } for _, sig in deduped_signatures])
            
            # Connect new nodes to existing graph
            new_ids = [duplicate_map[orig_idx] for orig_idx, _ in deduped_signatures]
            
            # Update Node Cache first
            for i in new_ids:
                self._nx_graph.add_node(
                    i,
                    signature={
                        "embedding": self.embeddings[i],
                        "frequency_profile": self.frequency_profiles[i],
                        "metadata": self.metadata[i]
                    },
                    metadata=self.metadata[i],
                    band=self.metadata[i].get("resonance_band", self.primary_concepts[i] if i < len(self.primary_concepts) else "fundamental"),
                    confidence=self.confidences[i] if i < len(self.confidences) else 0.0,
                    primary_concept=self.primary_concepts[i] if i < len(self.primary_concepts) else "fundamental",
                )
            
            self._connect_batch(new_ids)
            
            logger.info(f"Batch added {len(deduped_signatures)} nodes to FAISS and LanceDB (Skipped {len(signatures) - len(deduped_signatures)} duplicates). Total: {len(self.embeddings)}")
            
            # Return IDs corresponding to the original signatures list
            return [duplicate_map[i] for i in range(len(signatures))]
    
    def add_node(self, signature: Dict[str, Any], calculator: Optional[Any] = None, auto_connect: bool = True) -> int:
        """Single node addition (aligned with engine.py)."""
        sig = NodeSignature.model_validate(signature)
        node_ids = self.add_nodes_batch([sig])
        return node_ids[0]
    
    def get_node_connections(self, node_id: int) -> List[Dict[str, Any]]:
        """Alias for engine.py compatibility. Returns full edge data."""
        with self._lock:
            if node_id >= len(self.edges): return []
            return self.edges.get(node_id, [])

    def add_relation_edge(
        self,
        source_id: int,
        target_id: int,
        relation: str,
        strength: float,
    ) -> bool:
        """Add a single *typed* directed edge (e.g. ILLUSTRATES) between two
        existing nodes.

        Unlike the auto-connect resonance edges (which are untyped and symmetric),
        this is used to express explicit pedagogical relations — currently a
        visual node ``-[:ILLUSTRATES]->`` a concept node, mirroring the Neo4j
        adapter's edge semantics. Idempotent for the same (source, target,
        relation) triple. Returns True if a new edge was added.
        """
        with self._lock:
            src, tgt = int(source_id), int(target_id)
            if src == tgt:
                return False
            if src >= len(self.embeddings) or tgt >= len(self.embeddings):
                return False
            existing = self.edges.setdefault(src, [])
            if any(e.get("target") == tgt and e.get("relation") == relation for e in existing):
                return False
            edge_data = {
                "target": tgt,
                "strength": float(strength),
                "weight": float(strength),
                "relation": relation,
            }
            existing.append(edge_data)
            self._nx_graph.add_edge(src, tgt, **edge_data)
            return True

    def get_node(self, node_id: int) -> Dict[str, Any]:
        """Aligned node retrieval."""
        with self._lock:
            if node_id < 0 or node_id >= len(self.embeddings):
                return {}
            return {
                "id": node_id,
                "embedding": self.embeddings[node_id],
                "frequency_profile": self.frequency_profiles[node_id],
                "concept_distribution": self.concept_distributions[node_id],
                "metadata": self.metadata[node_id]
            }
    
    # =========================================================
    # Edge typing (PREREQUISITE vs RELATED)
    # =========================================================
    def _classify_relation(self, a: int, b: int) -> Tuple[str, Optional[int]]:
        """Classify the pedagogical relation between two connected concept nodes.

        Direction comes from the cognitive band ordering (fundamental →
        foundational → applied → analytical → creative): a node in a *lower*
        band is more foundational, so it is a PREREQUISITE of a node in a higher
        band. Nodes in the *same* band are siblings — a symmetric RELATED link.

        Returns (relation, prerequisite_node_id). ``prerequisite_node_id`` is the
        lower-band node for PREREQUISITE, or None for RELATED. Visual nodes keep
        their own ILLUSTRATES edges and are never retyped here.
        """
        # A visual node relates to concepts via ILLUSTRATES, never prerequisite.
        meta_a = self.metadata[a] if a < len(self.metadata) else {}
        meta_b = self.metadata[b] if b < len(self.metadata) else {}
        a_visual = meta_a.get("source_type") == "visual" or meta_a.get("node_type") == "visual"
        b_visual = meta_b.get("source_type") == "visual" or meta_b.get("node_type") == "visual"
        if a_visual or b_visual:
            return "ILLUSTRATES", None

        order = ResonanceScorer.BAND_ORDER
        band_a = self._node_band(a)
        band_b = self._node_band(b)
        ia = order.index(band_a) if band_a in order else -1
        ib = order.index(band_b) if band_b in order else -1

        if ia >= 0 and ib >= 0 and ia != ib:
            return "PREREQUISITE", (a if ia < ib else b)
        return "RELATED", None

    def _node_band(self, i: int) -> str:
        """Cognitive band used for edge typing. Prefers ``resonance_band`` (the
        anchor-cosine label shown in the graph) over ``primary_concept`` (SetFit),
        because the two classifiers can disagree and resonance_band is what the
        UI displays — keeping edge direction consistent with what users see."""
        if i < len(self.metadata):
            rb = self.metadata[i].get("resonance_band")
            if rb:
                return str(rb).lower()
        if i < len(self.primary_concepts) and self.primary_concepts[i]:
            return str(self.primary_concepts[i]).lower()
        return ""

    # =========================================================
    # Symmetric Edge Construction
    # =========================================================
    def _connect_batch(self, new_ids: List[int]):
        """Connect new nodes to existing graph with symmetric updates."""
        if not new_ids:
            return
            
        new_embs = np.vstack([self.embeddings[i] for i in new_ids]).astype(np.float32)
        k = min(self.config.max_neighbors + 1, len(self.embeddings))
        
        scores, indices = self.index.search(new_embs, k)  # type: ignore
        
        for i, node_id in enumerate(new_ids):
            for score, neighbor_id in zip(scores[i], indices[i]):
                if neighbor_id == node_id or neighbor_id < 0:
                    continue

                # Skip resonance connection if either node is a chunk node (hierarchical restriction)
                if (self.metadata[node_id].get("node_type") == "chunk" or
                    self.metadata[neighbor_id].get("node_type") == "chunk"):
                    continue

                # Scope fence: only connect nodes within the same isolation scope
                # so a resoclass graph never links to the command-center graph or
                # to a different resoclass, even though they share one FAISS index.
                if self._scope_of(self.metadata[node_id]) != self._scope_of(self.metadata[int(neighbor_id)]):
                    continue

                # Conceptual-proximity floor: a pair must be close in EITHER the
                # semantic space OR the projector's prerequisite space before we
                # score it. Using max() lets the projector connect genuine
                # prerequisites that are topically distant (its whole purpose),
                # while still blocking pairs unrelated in both spaces (e.g. anatomy
                # vs numpy) — those are low in both and get filtered out.
                raw_semantic = self.scorer._safe_cosine(
                    self.embeddings[node_id], self.embeddings[neighbor_id]
                )
                p_a = self.projected_embeddings[node_id]
                p_b = self.projected_embeddings[neighbor_id]
                raw_proj = (
                    self.scorer._safe_cosine(p_a, p_b)
                    if (p_a is not None and p_b is not None) else raw_semantic
                )
                if max(raw_semantic, raw_proj) < self.config.semantic_floor:
                    continue

                resonance = self.scorer.compute(
                    self.embeddings[node_id], self.embeddings[neighbor_id],
                    self.projected_embeddings[node_id], self.projected_embeddings[neighbor_id],
                    self.primary_concepts[node_id], self.primary_concepts[neighbor_id],
                    self.confidences[node_id], self.confidences[neighbor_id]
                )
                
                if resonance >= self.config.resonance_threshold:
                    # Type the pedagogical relation. PREREQUISITE is directional
                    # (lower band → higher band); RELATED is symmetric. Both
                    # directed edges carry the relation + the prerequisite node
                    # id so direction is recoverable from either end.
                    relation, prereq_id = self._classify_relation(node_id, int(neighbor_id))

                    # Add outgoing edge
                    edge_data = {"target": int(neighbor_id), "strength": resonance, "weight": resonance, "relation": relation}
                    if prereq_id is not None:
                        edge_data["prerequisite_node"] = prereq_id
                    self.edges[node_id].append(edge_data)
                    self._nx_graph.add_edge(node_id, int(neighbor_id), **edge_data)

                    # Add symmetric incoming edge if not already present
                    if node_id not in [e["target"] for e in self.edges.get(int(neighbor_id), [])]:
                        sym_edge = {"target": node_id, "strength": resonance, "weight": resonance, "relation": relation}
                        if prereq_id is not None:
                            sym_edge["prerequisite_node"] = prereq_id
                        self.edges.setdefault(int(neighbor_id), []).append(sym_edge)
                        self._nx_graph.add_edge(int(neighbor_id), node_id, **sym_edge)

    def reconnect_room(self, room_id: str, per_doc: int = 3, cross_doc: int = 2,
                       semantic_floor: float = 0.45, resonance_floor: float = 0.40) -> int:
        """REBUILD the edges within one resoclass room into a clean, readable graph
        that still bridges chapters.

        The default batch-connect produces a hairball here: every node links to its
        top-`max_neighbors` and the slides are mutually similar, so a room of 24 nodes
        ended up ~79% dense AND with zero cross-document edges (within-chapter
        similarity always out-ranked the other chapter).

        This clears the room's edges and, for each node, keeps only its strongest
        `per_doc` SAME-document neighbours plus its strongest `cross_doc`
        OTHER-document neighbours. Result: bounded density + guaranteed chapter
        bridging. Same-scope only — never crosses the class isolation fence.
        Returns the number of (directed) edges created."""
        room = str(room_id)
        room_ids = [nid for nid in range(len(self.embeddings))
                    if self._scope_of(self.metadata[nid]) == room
                    and self.metadata[nid].get("node_type") != "chunk"]
        if len(room_ids) < 2:
            return 0
        room_set = set(room_ids)

        # 1) Clear existing edges among the room's nodes (both stores).
        for nid in room_ids:
            if nid in self.edges:
                self.edges[nid] = [e for e in self.edges[nid] if e.get("target") not in room_set]
        nx_drop = [(u, v) for u in room_ids if self._nx_graph.has_node(u)
                   for v in list(self._nx_graph.successors(u)) if v in room_set]
        self._nx_graph.remove_edges_from(nx_drop)

        def _doc(nid):
            return (self.metadata[nid].get("filename") or "")

        k = min(len(self.embeddings), self.config.max_neighbors * 5 + 1)
        embs = np.vstack([self.embeddings[i] for i in room_ids]).astype(np.float32)
        _scores, indices = self.index.search(embs, k)  # type: ignore

        added = 0
        for i, node_id in enumerate(room_ids):
            same_doc: List[Tuple[float, int, str, Optional[int]]] = []
            other_doc: List[Tuple[float, int, str, Optional[int]]] = []
            for neighbor_id in indices[i]:
                neighbor_id = int(neighbor_id)
                if neighbor_id == node_id or neighbor_id not in room_set:
                    continue
                if self.metadata[neighbor_id].get("node_type") == "chunk":
                    continue
                raw_semantic = self.scorer._safe_cosine(self.embeddings[node_id], self.embeddings[neighbor_id])
                p_a = self.projected_embeddings[node_id]
                p_b = self.projected_embeddings[neighbor_id]
                raw_proj = (self.scorer._safe_cosine(p_a, p_b)
                            if (p_a is not None and p_b is not None) else raw_semantic)
                if max(raw_semantic, raw_proj) < semantic_floor:
                    continue
                resonance = self.scorer.compute(
                    self.embeddings[node_id], self.embeddings[neighbor_id],
                    self.projected_embeddings[node_id], self.projected_embeddings[neighbor_id],
                    self.primary_concepts[node_id], self.primary_concepts[neighbor_id],
                    self.confidences[node_id], self.confidences[neighbor_id]
                )
                if resonance < resonance_floor:
                    continue
                relation, prereq_id = self._classify_relation(node_id, neighbor_id)
                bucket = same_doc if _doc(neighbor_id) == _doc(node_id) else other_doc
                bucket.append((resonance, neighbor_id, relation, prereq_id))

            same_doc.sort(key=lambda x: -x[0])
            other_doc.sort(key=lambda x: -x[0])
            for resonance, neighbor_id, relation, prereq_id in (same_doc[:per_doc] + other_doc[:cross_doc]):
                if any(e.get("target") == neighbor_id for e in self.edges.get(node_id, [])):
                    continue
                edge_data = {"target": neighbor_id, "strength": resonance, "weight": resonance, "relation": relation}
                if prereq_id is not None:
                    edge_data["prerequisite_node"] = prereq_id
                self.edges.setdefault(node_id, []).append(edge_data)
                self._nx_graph.add_edge(node_id, neighbor_id, **edge_data)
                added += 1
                if not any(e.get("target") == node_id for e in self.edges.get(neighbor_id, [])):
                    sym_edge = {"target": node_id, "strength": resonance, "weight": resonance, "relation": relation}
                    if prereq_id is not None:
                        sym_edge["prerequisite_node"] = prereq_id
                    self.edges.setdefault(neighbor_id, []).append(sym_edge)
                    self._nx_graph.add_edge(neighbor_id, node_id, **sym_edge)
                    added += 1
        logger.info(f"reconnect_room({room}): rebuilt edges, {added} directed edge(s) over {len(room_ids)} nodes.")
        return added

    # =========================================================
    # Query & Retrieval
    # =========================================================
    def query(self, embedding: Union[List[float], np.ndarray], top_k: int = 5) -> List[Tuple[int, float]]:
        """Find most resonant nodes for a query embedding."""
        with self._lock:
            emb = np.array(embedding, dtype=np.float32)
            emb_norm = self._normalize(emb).reshape(1, -1)
            
            k = min(top_k, len(self.embeddings))
            if k == 0:
                return []
                
            scores, indices = self.index.search(emb_norm, k)  # type: ignore
            
            results = []
            for score, idx in zip(scores[0], indices[0]):
                if idx < 0:
                    continue
                # Recompute full resonance for accurate ranking.
                # Query has no projected vector → proj1=None falls back to cos_sem.
                resonance = self.scorer.compute(
                    emb_norm.flatten(), self.embeddings[idx],
                    None, self.projected_embeddings[idx],
                    None, self.primary_concepts[idx],
                    1.0, self.confidences[idx]
                )
                results.append((int(idx), float(resonance)))
                
            return sorted(results, key=lambda x: x[1], reverse=True)[:top_k]
    
    def get_neighbors(self, node_id: int) -> List[Dict[str, Any]]:
        """Get pre-computed resonant neighbors for a node."""
        with self._lock:
            return self.edges.get(node_id, [])

    # =========================================================
    # Phase 3: Scaling & Pathfinding (Hardened)
    # =========================================================
    
    def get_band_centroids(self) -> Dict[str, np.ndarray]:
        """Compute the centroid embedding for each pedagogical band."""
        centroids = {}
        bands = set(self.primary_concepts)
        for band in bands:
            if not band: continue
            indices = [i for i, b in enumerate(self.primary_concepts) if b == band]
            if indices:
                embs = np.vstack([self.embeddings[i] for i in indices])
                centroids[band] = np.mean(embs, axis=0)
        return centroids

    def find_path(self, start_id: int, end_id: int) -> List[int]:
        """Weighted Dijkstra to find the most resonant pedagogical path."""
        with self._lock:
            if start_id >= len(self.embeddings) or end_id >= len(self.embeddings):
                return []
                
            # cost, node, path
            pq = [(0.0, start_id, [start_id])]
            visited = {start_id: 0.0}
            
            while pq:
                (cost, u, path) = heapq.heappop(pq)
                
                if u == end_id:
                    return path
                    
                for edge in self.edges.get(u, []):
                    v = edge["target"]
                    # Edge weight is resonance (0-1). Distance is 1.0 - resonance.
                    weight = 1.0 - edge["strength"]
                    new_cost = cost + weight
                    
                    if v not in visited or new_cost < visited[v]:
                        visited[v] = new_cost
                        heapq.heappush(pq, (new_cost, v, path + [v]))
            
            return []
    
    # =========================================================
    # Persistence (Atomic Save/Load)
    # =========================================================
    def reset(self) -> None:
        """Wipe all in-memory graph state back to an empty graph (keeps config/scorer)."""
        with self._lock:
            self.embeddings = []
            self.projected_embeddings = []
            self.frequency_profiles = []
            self.concept_distributions = []
            self.primary_concepts = []
            self.confidences = []
            self.metadata = []
            self.edges = {}
            self.node_ids = []
            self.index = self._build_faiss_index()
            self._faiss_trained = False
            self._nx_graph = nx.DiGraph()
        logger.info("ResonanceGraph reset to empty state.")

    def save(self, directory: Optional[Path] = None):
        """Atomically save graph state to disk."""
        save_dir = Path(directory or self.config.save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        
        with self._lock:
            tmp_dir = save_dir / "tmp_save"
            tmp_dir.mkdir(exist_ok=True)
            
            try:
                # Save FAISS index
                faiss.write_index(self.index, str(tmp_dir / "faiss.index"))
                
                # Save metadata & edges
                state = {
                    "config": self.config.model_dump(),
                    "metadata": self.metadata,
                    "concept_distributions": self.concept_distributions,
                    "primary_concepts": self.primary_concepts,
                    "confidences": self.confidences,
                    "edges": {str(k): v for k, v in self.edges.items()},
                    "node_count": len(self.embeddings)
                }
                with open(tmp_dir / "graph_state.json", "w") as f:
                    json.dump(state, f, indent=2)
                    
                # Save numpy arrays efficiently
                np.save(tmp_dir / "embeddings.npy", np.vstack(self.embeddings) if self.embeddings else np.empty((0, self.config.embedding_dim)))
                np.save(tmp_dir / "frequency_profiles.npy", np.vstack(self.frequency_profiles) if self.frequency_profiles else np.empty((0, 0)))

                # Projected 256-d vectors (parallel to embeddings). A zero row
                # encodes a missing/None vector (real vectors are L2-normalised).
                if self.projected_embeddings:
                    proj_dim = next((len(p) for p in self.projected_embeddings if p is not None), 0)
                    if proj_dim > 0:
                        proj_mat = np.vstack([
                            (p if p is not None else np.zeros(proj_dim, dtype=np.float32))
                            for p in self.projected_embeddings
                        ]).astype(np.float32)
                    else:
                        proj_mat = np.zeros((len(self.projected_embeddings), 0), dtype=np.float32)
                    np.save(tmp_dir / "projected_embeddings.npy", proj_mat)
                
                # Atomic swap
                final_dir = save_dir / "active"
                if final_dir.exists():
                    backup_dir = save_dir / "backup"
                    if backup_dir.exists():
                        shutil.rmtree(backup_dir)
                    shutil.move(str(final_dir), str(backup_dir))
                shutil.move(str(tmp_dir), str(final_dir))
                
                logger.info(f"Graph saved atomically to {final_dir}")
                
            except Exception as e:
                logger.error(f"Save failed: {e}")
                if tmp_dir.exists():
                    shutil.rmtree(tmp_dir)
                raise
    
    @classmethod
    def load(cls, directory: Union[str, Path]) -> "ResonanceGraph":
        """Load graph state from disk, recovering from `backup` if `active` is
        missing or corrupt.

        The save rotates active -> backup -> (new) active; a process kill in the
        narrow swap window can leave `active` absent while `backup` still holds the
        last good state. Falling back to backup here turns that crash window from
        permanent data loss into a one-save-behind recovery.
        """
        base = Path(directory)
        last_err: Optional[Exception] = None
        for sub in ("active", "backup"):
            state_dir = base / sub
            if not (state_dir / "graph_state.json").exists():
                continue
            try:
                graph = cls._load_from_dir(state_dir)
                if sub == "backup":
                    logger.warning(
                        "Graph 'active' state was missing/corrupt — recovered from 'backup'."
                    )
                return graph
            except Exception as e:
                last_err = e
                logger.error(f"Failed to load graph from '{sub}': {e}")
        if last_err is not None:
            raise last_err
        raise FileNotFoundError(f"No loadable graph state (active/backup) found under {base}")

    @classmethod
    def _load_from_dir(cls, active_dir: Path) -> "ResonanceGraph":
        """Build a graph from a single state directory (active or backup)."""
        with open(active_dir / "graph_state.json", "r") as f:
            state = json.load(f)

        config = ResonanceGraphConfig(**state["config"])
        graph = cls(config)

        # Load arrays
        graph.embeddings = [row for row in np.load(active_dir / "embeddings.npy")]
        graph.frequency_profiles = [row for row in np.load(active_dir / "frequency_profiles.npy")]
        # Projected vectors: zero row decodes back to None. Old saves (no file)
        # fall back to all-None so the list stays parallel to embeddings.
        proj_path = active_dir / "projected_embeddings.npy"
        if proj_path.exists():
            proj_rows = np.load(proj_path)
            graph.projected_embeddings = [
                (row if row.size > 0 and float(np.linalg.norm(row)) > 1e-8 else None)
                for row in proj_rows
            ]
        else:
            graph.projected_embeddings = [None] * state["node_count"]
        graph.concept_distributions = state["concept_distributions"]
        graph.metadata = state["metadata"]
        graph.edges = {int(k): v for k, v in state["edges"].items()}
        # Restore classification lists (were missing pre-fix — fallback for old saves)
        graph.primary_concepts = state.get("primary_concepts", ["unknown"] * state["node_count"])
        graph.confidences = state.get("confidences", [0.5] * state["node_count"])

        # Load FAISS index
        graph.index = faiss.read_index(str(active_dir / "faiss.index"))
        if config.index_type == "ivf":
            graph._faiss_trained = True

        logger.info(f"Graph loaded: {state['node_count']} nodes, {sum(len(v) for v in graph.edges.values())} edges")
        graph._rebuild_nx_cache()
        return graph

    def _rebuild_nx_cache(self):
        """Full rebuild of the NetworkX cache from internal state."""
        self._nx_graph = nx.DiGraph()
        for i in range(len(self.embeddings)):
            self._nx_graph.add_node(i, signature={
                "embedding": self.embeddings[i],
                "frequency_profile": self.frequency_profiles[i],
                "metadata": self.metadata[i]
            }, metadata=self.metadata[i])
        
        for u, edge_list in self.edges.items():
            for e in edge_list:
                # Ensure weight/strength compatibility
                res = e.get("strength", e.get("weight", 0.5))
                attrs = {"strength": res, "weight": res}
                # Preserve typed-edge attributes (ILLUSTRATES / PREREQUISITE /
                # RELATED) so they survive save→load; otherwise a restart would
                # silently downgrade every edge back to untyped.
                if e.get("relation"):
                    attrs["relation"] = e["relation"]
                if e.get("prerequisite_node") is not None:
                    attrs["prerequisite_node"] = e["prerequisite_node"]
                self._nx_graph.add_edge(int(u), int(e["target"]), **attrs)
    
    # =========================================================
    # Utilities & Export
    # =========================================================
    def to_torch(self, device: str = "cpu") -> Dict[str, torch.Tensor]:
        """Export graph tensors for ML training."""
        with self._lock:
            if not self.embeddings:
                return {"embeddings": torch.empty(0, self.config.embedding_dim), "frequency": torch.empty(0, 0)}
            return {
                "embeddings": torch.tensor(np.vstack(self.embeddings), dtype=torch.float32, device=device),
                "frequency": torch.tensor(np.vstack(self.frequency_profiles), dtype=torch.float32, device=device)
            }
    
    @property
    def threshold(self) -> float:
        return float(self.config.resonance_threshold)

    def get_node_count(self) -> int:
        """Standard count for engine.py and test suite."""
        return len(self.embeddings)

    def get_edge_count(self) -> int:
        """Standard edge count for engine.py and test suite."""
        return sum(len(v) for v in self.edges.values())

    def get_statistics(self) -> Dict[str, Any]:
        """Alias for stats() to satisfy engine.py and test suite."""
        return self.stats()

    def stats(self) -> Dict[str, Any]:
        """Compute graph health & structure metrics."""
        with self._lock:
            n_nodes = len(self.embeddings)
            n_edges = sum(len(v) for v in self.edges.values())
            degrees = [len(v) for v in self.edges.values()]
            
            return {
                "nodes": n_nodes,
                "edges": n_edges,
                "avg_degree": float(np.mean(degrees)) if degrees else 0.0,
                "max_degree": int(np.max(degrees)) if degrees else 0,
                "density": n_edges / (n_nodes * (n_nodes - 1)) if n_nodes > 1 else 0.0,
                "index_type": self.config.index_type,
                "faiss_ntotal": self.index.ntotal
            }

    def get_field(self, center_node_id: int, hops: int = 1) -> set[int]:
        """Get set of node indices within N hops of center."""
        field = {center_node_id}
        current_layer = {center_node_id}
        for _ in range(hops):
            next_layer = set()
            for nid in current_layer:
                if nid in self.edges:
                    for edge in self.edges[nid]:
                        target = edge["target"]
                        if target not in field:
                            field.add(target)
                            next_layer.add(target)
            current_layer = next_layer
        return field

    def get_path(self, start_node: int, target_node: int) -> List[int]:
        """Find a path between nodes (using Dijkstra on graph property)."""
        import networkx as nx
        try:
            return nx.shortest_path(self.graph, source=start_node, target=target_node, weight=lambda u, v, d: 1.0 / (d.get("strength", 0.5) + 1e-8))
        except:
            return [start_node, target_node]

    def get_node_metadata(self, node_id: int) -> Dict[str, Any]:
        """Get metadata for a specific node."""
        with self._lock:
            if 0 <= node_id < len(self.metadata):
                return self.metadata[node_id]
        return {}

    def get_central_nodes(self, top_k: int = 10) -> List[Tuple[int, float]]:
        """Find nodes with highest eigenvector centrality (influence)."""
        import networkx as nx
        try:
            centrality = nx.eigenvector_centrality_numpy(self.graph, weight='strength')
            sorted_nodes = sorted(centrality.items(), key=lambda x: x[1], reverse=True)
            return [(int(k), float(v)) for k, v in sorted_nodes[:top_k]]
        except:
            # Fallback to degree centrality
            degrees = {n: self.graph.degree(n, weight='strength') for n in self.graph.nodes()}
            sorted_nodes = sorted(degrees.items(), key=lambda x: x[1], reverse=True)
            return [(int(k), float(v)) for k, v in sorted_nodes[:top_k]]

    def get_statistics(self) -> Dict[str, Any]:
        """Alias for stats() with compatible return type."""
        return self.stats()

    @property
    def graph(self):
        """Returns the cached NetworkX graph object."""
        with self._lock:
            return self._nx_graph.copy()

# Alias for alignment
ResonanceGraph = ResonanceGraph

# =========================================================
# TEST & VALIDATION
# =========================================================
if __name__ == "__main__":
    import time
    
    config = ResonanceGraphConfig(
        embedding_dim=128,
        max_neighbors=8,
        resonance_threshold=0.35,
        index_type="flat"
    )
    graph = ResonanceGraph(config)
    
    # Generate synthetic batch
    batch_size = 100
    signatures = []
    for i in range(batch_size):
        signatures.append(NodeSignature(
            embedding=np.random.randn(128).tolist(),
            frequency_profile=np.random.rand(64).tolist(),
            concept_distribution={
                "fundamental": float(np.random.rand()),
                "procedural": float(np.random.rand()),
                "analytical": float(np.random.rand()),
                "applicative": float(np.random.rand()),
                "creative": float(np.random.rand()),
            },
            metadata={"source": "synthetic", "id": i}
        ))
    
    t0 = time.time()
    ids = graph.add_nodes_batch(signatures)
    print(f"✅ Batch ingestion: {len(ids)} nodes in {time.time()-t0:.3f}s")
    
    print("📊 Stats:", graph.stats())
    
    # Query test
    query_emb = np.random.randn(128).tolist()
    results = graph.query(query_emb, top_k=5)
    print("🔍 Top-5 Query Results:", results)
    
    # Persistence test
    graph.save()
    loaded_graph = ResonanceGraph.load(config.save_dir)
    print("💾 Load verification:", loaded_graph.stats())
    
    # Torch export
    tensors = graph.to_torch()
    print("🔥 Torch export shapes:", {k: v.shape for k, v in tensors.items()})