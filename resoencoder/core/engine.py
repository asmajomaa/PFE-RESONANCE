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
import logging
import torch

from .encoder import ResonanceEncoder
from .graph import ResonanceGraph
from .tuner import ResonanceTuner
from .vectordb_manager import VectorDBManager

logger = logging.getLogger(__name__)


def create_resonance_engine(
    model: Optional[str] = None,
    text_model: Optional[str] = None,
    resonance_dim: int = 384,
    frequency_bands: int = 64,
    resonance_threshold: float = 0.5,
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
    effective_model = model or text_model or 'sentence-transformers/all-MiniLM-L6-v2'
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
        text_model: str = 'sentence-transformers/all-MiniLM-L6-v2',
        resonance_dim: int = 384,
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
        
        print("\n2. Initializing Graph...")
        self.graph = ResonanceGraph(threshold=graph_threshold, resonance_dim=resonance_dim)
        
        print("\n3. Initializing Tuner...")
        self.tuner = ResonanceTuner(encoder=self.encoder, graph=self.graph)
        
        print("\n4. Initializing Vector Database...")
        self.vector_db = VectorDBManager(
            db_path="./.resonance_vectors",
            embedding_dim=self.encoder.embedding_dim
        )
        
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
            
        # 1. Encode content with sentence-level analysis
        signature = self.encoder.encode_with_sentences(
            text, 
            content_type=metadata.get('content_type', 'theory'),
            metadata=metadata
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
                        if k.startswith("meta_")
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
                        if k.startswith("meta_")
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
        """Return a node's full data from the graph."""
        return self.graph.get_node(node_id)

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
                    'metadata': meta
                })
            
            # Calculate path strength (average edge resonance)
            edge_strengths = [
                self.graph.graph.edges[u, v]['strength']
                for u, v in zip(path[:-1], path[1:])
                if self.graph.graph.has_edge(u, v)
            ]
            path_strength = np.mean(edge_strengths) if edge_strengths else 0.0
            
            return {
                'success': True,
                'learning_path': {
                    'path_length': len(path),
                    'path_strength': float(path_strength),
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

    # =========================================================================
    # STUDENT ANALYSIS & ASSESSMENT
    # =========================================================================
    
    def analyze_student_understanding(
        self, 
        answer: str, 
        context_node_id: Optional[int] = None,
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
            if context_node_id is not None and context_node_id in self.graph.graph.nodes():
                lesson_node = self.graph.get_node(context_node_id)
                lesson_sig = lesson_node.get('signature', lesson_node)
            else:
                # Fallback: search by topic text
                lookup_text = context_text or "educational content"
                if self.encoder.text_model is not None:
                    lookup_vector = self.encoder.text_model.encode(lookup_text)
                else:
                    lookup_vector = self.encoder._hash_embed(lookup_text)
                    
                results = self.vector_db.search(lookup_vector, top_k=1)
                if len(results) > 0:
                    row = results.iloc[0]
                    lesson_sig = {
                        'embedding': row['vector'],
                        'frequency_profile': self.encoder._simple_frequency_profile(
                            row['vector'], 
                            self.encoder.num_frequency_bands
                        ),
                        'content_type': row.get('meta_content_type', 'theory')
                    }
                else:
                    lesson_sig = answer_sig  # Self-comparison fallback
            
            # Calculate resonance metrics
            res = self.encoder.calculate_resonance(answer_sig, lesson_sig)
            
            feedback = (
                "Great resonance! Your answer aligns well with the core concepts."
                if res['strength'] > 0.7 
                else "Consider reviewing the fundamental concepts for better alignment."
            )
            
            return {
                'success': True,
                'understanding_level': float(res['strength']),
                'semantic_resonance': float(res.get('semantic_score', 0)),
                'structural_resonance': float(res.get('frequency_score', 0)),
                'feedback': feedback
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
    
    def generate_summary(
        self, 
        node_id: int, 
        num_sentences: int = 3
    ) -> Dict[str, Any]:
        """Generate a concise summary for a node."""
        summary = self.tuner.generate_summary(node_id, num_sentences)
        return {'node_id': node_id, 'summary': summary}

    def generate_quiz(
        self, 
        node_id: int, 
        num_questions: int = 3
    ) -> Dict[str, Any]:
        """Generate a quiz for a node."""
        questions = self.tuner.generate_quiz(node_id, num_questions=num_questions)
        node = self.get_material(node_id)
        title = node.get('metadata', {}).get('title', f'Material {node_id}')
        return {
            'material_title': title, 
            'questions': questions, 
            'num_questions': len(questions)
        }

    def generate_exercises(
        self, 
        node_id: int, 
        num_exercises: int = 3
    ) -> List[Dict[str, Any]]:
        """Generate practice exercises for a node."""
        return self.tuner.generate_exercises(node_id, num_exercises=num_exercises)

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
                'centrality_score': float(centrality_score)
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
                            "strength": float(edge_data['strength']),
                            "type": edge_data.get('resonance_type', 'semantic')
                        })
            
            avg_resonance = (
                sum(l['strength'] for l in links) / len(links) 
                if links else 0.0
            )
            
            return {
                "success": True,
                "visualization_data": {
                    "nodes": nodes,
                    "links": links,
                    "center": str(center_node_id),
                    "statistics": {
                        "nodes_count": len(nodes),
                        "links_count": len(links),
                        "avg_resonance": float(avg_resonance)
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
            table = self.vector_db.db.open_table(self.vector_db.table_name)
            df = table.to_pandas()
            
            if limit:
                df = df.head(limit)
                
            count = 0
            for _, row in df.iterrows():
                sig = row.get("resonance_signature", {})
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
                            if k.startswith("meta_")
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
                    auto_connect=True,
                    node_id=node_id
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
            'statistics': {
                **graph_stats,
                'vector_db_size': getattr(self.vector_db, 'count', lambda: 0)()
            }
        }
    
    def get_engine_status(self) -> Dict[str, Any]:
        """Alias for get_status() for backwards compatibility."""
        return self.get_status()
    
    def get_graph_statistics(self) -> Dict[str, Any]:
        """Get graph-specific statistics."""
        return self.graph.get_statistics()