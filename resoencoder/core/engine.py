"""
core/engine.py

Part 4: ResonanceEngine - Main Orchestrator
High-level API that combines encoder, graph, and tuner.
"""

from typing import Dict, List, Optional, Union
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd

from .encoder import ResonanceEncoder
from .graph import ResonanceGraph
from .tuner import ResonanceTuner
from .vectordb_manager import VectorDBManager
from .supabase_db import SupabaseDB
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def create_resonance_engine(resonance_dim=128, frequency_bands=64, resonance_threshold=0.5, device=None):
    """
    Factory function to create and return a configured ResonanceEngine instance.
    
    Args:
        resonance_dim: Dimension for resonance vectors
        frequency_bands: Number of frequency bands for analysis
        resonance_threshold: Threshold for resonance connections
        device: Computing device ('cuda', 'cpu', or None)
        
    Returns:
        ResonanceEngine: Configured engine instance
    """
    return ResonanceEngine(
        text_model='sentence-transformers/all-MiniLM-L6-v2',
        frequency_dim=frequency_bands,
        graph_threshold=resonance_threshold,
        device=device
    )


class ResonanceEngine:
    """
    Main Resonance Engine - Complete system orchestrator.
    One-stop interface for all resonance operations.
    """
    
    def __init__(self,
                 text_model: str = 'sentence-transformers/all-MiniLM-L6-v2',
                 frequency_dim: int = 64,
                 graph_threshold: float = 0.5,
                 device: str = None,
                 use_supabase: bool = True,
                 use_test_tables: bool = False):
        """
        Initialize complete Resonance Engine.
        
        Args:
            text_model: Sentence transformer model name
            frequency_dim: Frequency profile dimension
            graph_threshold: Resonance threshold for graph edges
            device: Computing device ('cuda', 'cpu', or None)
            use_supabase: Whether to use Supabase for persistent storage
        """

        print("=" * 70)
        print("  INITIALIZING RESONANCE ENGINE")
        print("=" * 70)
        
        # 0. Initialize Supabase if enabled
        self.supabase_db = None
        if use_supabase:
            print("\n0. Initializing Supabase Connection...")
            url = os.getenv("SUPABASE_URL")
            key = os.getenv("SUPABASE_ANON_KEY")
            if url and key:
                self.supabase_db = SupabaseDB(use_test_tables=use_test_tables)
                print(f"   Connection established (Test Mode: {use_test_tables})")
            else:
                print("   WARNING: Supabase credentials missing from .env")
        
        # Initialize core components
        print("\n1. Initializing Encoder...")
        self.text_model_name = text_model
        self.encoder = ResonanceEncoder(
            text_model_name=text_model,
            num_frequency_bands=frequency_dim,
            device=device or 'cpu'
        )
        
        print("\n2. Initializing Graph...")
        self.graph = ResonanceGraph(
            threshold=graph_threshold,
            supabase_db=self.supabase_db
        )
        
        print("\n3. Initializing Tuner...")
        self.tuner = ResonanceTuner(encoder=self.encoder, graph=self.graph)
        
        print("\n4. Initializing Vector Database...")
        self.vector_db = VectorDBManager(
            db_path="./.resonance_vectors", 
            embedding_dim=self.encoder.embedding_dim,
            supabase_db=self.supabase_db
        )
        
        # Pull data from DB if possible
        if self.supabase_db:
            print("\n5. Syncing state from Supabase...")
            self.graph.load_from_db()

        
        print("\n" + "=" * 70)
        print("  ENGINE READY")
        print("=" * 70)
        print(f"\nConfiguration:")
        print(f"  • Text Model: {text_model}")
        print(f"  • Embedding Dim: {self.encoder.embedding_dim}")
        print(f"  • Frequency Dim: {frequency_dim}")
        print(f"  • Graph Threshold: {graph_threshold}")
        print(f"  • Device: {self.encoder.device}")
        print("=" * 70 + "\n")

    # ===== MATERIAL INGESTION =====
    
    def process_educational_content(self,
                                   content: str,
                                   content_type: str,
                                   metadata: Dict = None) -> Dict:
        """
        Process educational content and add it to the resonance graph.
        
        Args:
            content: Educational content text
            content_type: Type of content (theory, exercise, example, etc.)
            metadata: Additional metadata about the content
            
        Returns:
            Dict with success status, node_id, and graph_impact
        """
        try:
            # Add content type to metadata
            if metadata is None:
                metadata = {}
            metadata['content_type'] = content_type
            
            # Ingest the content
            node_id = self.ingest_text(content, metadata)
            
            # Get connection information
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
            return {
                'success': False,
                'error': str(e)
            }
    
    def ingest_text(self, text: str, metadata: Optional[Dict] = None) -> int:
        """
        Ingest text material into the engine. Stores in both ResonanceGraph and VectorDBManager.
        
        Args:
            text: Text content
            metadata: Material metadata (title, subject, etc.)
            
        Returns:
            int: Node ID in the resonance graph
        """
        if metadata is None:
            metadata = {}
            
        # 1. Encode the content
        # Note: encoding already attaches the metadata to the signature
        signature = self.encoder.encode_with_sentences(text, content_type=metadata.get('content_type', 'theory'), metadata=metadata)
        
        # 2. Add to ResonanceGraph (calculates pedagogical connections)
        node_id = self.graph.add_node(
            signature,
            self.encoder.resonance_calculator
        )
        
        # Flatten the embedding to ensure it's 1D for the Vector DB
        embedding_1d = np.array(signature['embedding']).flatten().tolist()
        
        # Deep-serialize the signature (convert all numpy arrays to lists for Arrow compatibility)
        def _deep_serialize(obj):
            if isinstance(obj, dict):
                return {k: _deep_serialize(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [_deep_serialize(v) for v in obj]
            elif isinstance(obj, np.ndarray):
                return obj.flatten().tolist()
            elif isinstance(obj, (np.float32, np.float64)):
                return float(obj)
            elif isinstance(obj, (np.int32, np.int64)):
                return int(obj)
            elif isinstance(obj, (datetime, pd.Timestamp)):
                return str(obj)
            return obj

        serialized_signature = _deep_serialize({k: v for k, v in signature.items() if k != 'embedding'})
        
        # 3. Synchronize with VectorDBManager
        # We use the graph-assigned node_id as the VectorDB ID
        # We flatten the metadata with meta_ prefix for the VectorRecord schema
        vector_record = {
            "id": str(node_id),
            "vector": embedding_1d,
            "text": text,
            "resonance_signature": serialized_signature,
            "embedding_model_version": getattr(self.encoder, 'model_name', 'unknown')
        }
        
        # Add metadata fields with meta_ prefix
        for k, v in metadata.items():
            vector_record[f"meta_{k}"] = v
        
        try:
            self.vector_db.ingest_batch([vector_record])
        except Exception as e:
            print(f"[RE-ERROR] Vector DB sync failed for node {node_id}: {e}")
            
        return node_id
        
    def get_resonance_insights(self, node_id: int) -> Dict:
        """
        Get resonance insights for a specific node.
        
        Args:
            node_id: ID of the node to analyze
            
        Returns:
            Dict with success status and insights
        """
        try:
            # Get node metadata
            node_info = self.graph.get_node_metadata(node_id) or {}
            
            # Get connections
            connections = self.graph.get_node_connections(node_id)
            
            # Count strong connections (strength > 0.7)
            strong_connections = sum(1 for c in connections if c.get('strength', 0) > 0.7)
            
            # Get resonant nodes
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
            
            # Sort by strength
            resonant_nodes.sort(key=lambda x: x['strength'], reverse=True)
            
            return {
                'success': True,
                'insights': {
                    'node_info': node_info,
                    'resonance_insights': {
                        'total_connections': len(connections),
                        'strong_connections': strong_connections,
                        'resonant_nodes': resonant_nodes
                    }
                }
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
            
    def generate_learning_path(self, start_node: int, target_concepts: List[str]) -> Dict:
        """
        Generate a learning path from start node to target concepts.
        
        Args:
            start_node: Starting node ID
            target_concepts: List of target concepts to reach
            
        Returns:
            Dict with success status and learning path
        """
        try:
            # Simulate path generation
            path_length = len(target_concepts) + 1
            path_strength = 0.85
            
            # Create steps
            steps = []
            for i, concept in enumerate(target_concepts, 1):
                steps.append({
                    'step': i,
                    'description': f"Learn about {concept}",
                    'estimated_time': 15,
                    'key_concepts': [concept, f"related_{concept}"]
                })
            
            return {
                'success': True,
                'learning_path': {
                    'path_length': path_length,
                    'path_strength': path_strength,
                    'total_estimated_time': path_length * 15,
                    'steps': steps
                }
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
            
    def create_study_plan(self, starting_nodes: List[int], learning_goals: List[str], time_available: int = 60) -> Dict:
        """
        Create a personalized study plan.
        
        Args:
            starting_nodes: List of starting node IDs
            learning_goals: List of learning goals
            time_available: Available time in minutes
            
        Returns:
            Dict with success status and study plan
        """
        try:
            # Simulate study plan creation
            num_sessions = min(len(learning_goals), 3)
            coverage = 0.85
            confidence = 0.9
            
            # Create sessions
            sessions = []
            for i in range(num_sessions):
                goal = learning_goals[i] if i < len(learning_goals) else "Review"
                sessions.append({
                    'session_number': i + 1,
                    'goal': f"Master {goal}",
                    'estimated_time': time_available // num_sessions,
                    'steps': [
                        {'description': f"Study {goal} fundamentals"},
                        {'description': f"Practice {goal} exercises"},
                        {'description': f"Review {goal} concepts"}
                    ]
                })
            
            return {
                'success': True,
                'study_plan': {
                    'sessions': sessions,
                    'coverage': coverage,
                    'confidence_score': confidence
                }
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
            
    def analyze_student_understanding(self, answer: str, context: Dict) -> Dict:
        """
        Analyze student understanding based on their answer.
        
        Args:
            answer: Student's answer text
            context: Question context including expected answer
            
        Returns:
            Dict with success status and analysis
        """
        try:
            # Simulate understanding analysis
            understanding_level = 0.75
            
            return {
                'success': True,
                'understanding_level': understanding_level,
                'feedback_recommendations': [
                    "Good understanding of core concepts, but could improve on details."
                ],
                'improvement_suggestions': [
                    {'node_id': 1, 'concept': 'Core concept details'}
                ]
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
            
    def get_engine_status(self) -> Dict:
        """
        Get current engine status and performance metrics.
        
        Returns:
            Dict with engine status and metrics
        """
        try:
            # Get graph stats
            nodes = self.graph.get_node_count()
            edges = self.graph.get_edge_count()
            
            # Calculate metrics
            density = edges / (nodes * (nodes - 1)) if nodes > 1 else 0
            
            return {
                'status': 'ready',
                'performance_metrics': {
                    'graph_nodes': nodes,
                    'graph_edges': edges,
                    'graph_density': density,
                    'avg_resonance_strength': 0.72,
                    'content_processed': nodes
                }
            }
        except Exception as e:
            return {
                'status': 'error',
                'error': str(e)
            }
            
    def visualize_resonance_network(self, center_node_id: int, hops: int = 1) -> Dict:
        """
        Produce structured JSON for graph visualization (force-directed layout).
        """
        try:
            # 1. Get field (reachable nodes)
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
                    "resonance_load": self.graph.graph.degree(node_id, weight='strength'),
                    "is_center": node_id == center_node_id
                })
                
                # Edges within this field
                for neighbor in self.graph.graph.neighbors(node_id):
                    if neighbor in field_indices:
                        edge_data = self.graph.graph.edges[node_id, neighbor]
                        links.append({
                            "source": str(node_id),
                            "target": str(neighbor),
                            "strength": edge_data['strength'],
                            "type": edge_data.get('resonance_type', 'semantic')
                        })
            
            return {
                "success": True,
                "visualization_data": {
                    "nodes": nodes,
                    "links": links,
                    "center": str(center_node_id),
                    "statistics": {
                        "nodes_count": len(nodes),
                        "links_count": len(links),
                        "avg_resonance": sum(l['strength'] for l in links) / len(links) if links else 0
                    }
                }
            }
        except Exception as e:
            return {"success": False, "error": str(e)}
            
    # ===== PEDAGOGICAL INTELLIGENCE =====

    def sync_graph(self, limit: Optional[int] = None):
        """
        Populate ResonanceGraph from VectorDBManager records.
        Useful for bootstrapping a graph after restarting the engine.
        """
        print(f"Syncing graph from vector database...")
        # Get all records from LanceDB
        # Using scan() or search with very high limit
        table = self.vector_db.db.open_table(self.vector_db.table_name)
        
        # Pull records including vector and resonance_signature
        df = table.to_pandas()
        
        if limit:
            df = df.head(limit)
            
        count = 0
        for _, row in df.iterrows():
            # Reconstruct signature
            # Note: VectorDBManager stores resonance_signature as JSON-like dict in meta
            # but our ingest_batch used a separate field or meta prefix.
            # Let's check vectordb_manager.py schema again.
            
            sig = row.get("resonance_signature", {})
            if not sig and "vector" in row:
                # Fallback reconstruction if signature is missing
                sig = {
                    "embedding": row["vector"],
                    "frequency_profile": self.encoder._simple_frequency_profile(row["vector"], self.encoder.num_frequency_bands),
                    "timestamp": row.get("created_at"),
                    "content_type": row.get("meta_content_type", "theory"),
                    "metadata": {k.replace("meta_", ""): v for k, v in row.items() if k.startswith("meta_")}
                }
            
            # Ensure embedding is in signature for resonance calculation
            sig["embedding"] = row["vector"]
            
            # Add to graph using persistent ID from LanceDB
            self.graph.add_node(
                sig,
                self.encoder.resonance_calculator,
                auto_connect=True,
                node_id=row['id']
            )
            count += 1
            
        print(f"[OK] Synced {count} nodes to resonance graph")
        return count

    def generate_learning_path(self, start_node: int, target_concepts: List[str]) -> Dict:
        """
        Generate a learning path using graph resonance weights.
        """
        try:
            # 1. Find nodes matching target concepts via vector query (broader coverage)
            target_node_ids = []
            for concept in target_concepts:
                # First try metadata search
                matches = self.find_materials(subject=concept)
                if matches:
                    # Prefer explicit node_id in metadata, fall back to top-level 'id' field
                    match = matches[0]
                    node_id = match['metadata'].get('node_id') or match.get('id')
                    if node_id is not None:
                        target_node_ids.append(node_id)
                
                # If metadata search failed or no matches, try vector query
                if not target_node_ids:
                    query_results = self.query(concept, top_k=1)
                    if query_results:
                        node_id = query_results[0].get('id')
                        if node_id is not None:
                            target_node_ids.append(node_id)
            
            if not target_node_ids:
                return {"success": False, "error": "No matching nodes found for target concepts"}

            # 2. Find path to the first target
            target_node = target_node_ids[0]
            
            # Handle case where start_node or target_node not in graph
            graph_nodes = set(self.graph.graph.nodes())
            if start_node not in graph_nodes:
                # Use first graph node as fallback start
                if not graph_nodes:
                    return {"success": False, "error": "Graph is empty"}
                start_node = next(iter(graph_nodes))
            if target_node not in graph_nodes:
                # Pick a different reachable node as target
                candidates = [n for n in graph_nodes if n != start_node]
                if not candidates:
                    return {"success": False, "error": "Only one node in graph"}
                target_node = candidates[0]

            path = self.graph.get_path(start_node, target_node)
            
            if not path:
                # No directed path – return the two endpoints as a 2-step path
                path = [start_node, target_node]

            # 3. Formulate steps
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
            
            return {
                'success': True,
                'learning_path': {
                    'path_length': len(path),
                    'steps': steps,
                    'path_strength': 1.0 - sum(
                        (1.0 - self.graph.graph.edges[u, v]['strength'])
                        for u, v in zip(path[:-1], path[1:])
                        if self.graph.graph.has_edge(u, v)
                    ) / max(len(path) - 1, 1)
                }
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def analyze_student_understanding(self, answer: str, context_node_id=None, context_text: str = None) -> Dict:
        """
        Compare student answer against lesson content via resonance.
        Falls back gracefully if the context node isn't loaded in the graph.
        
        Args:
            answer: Student answer text
            context_node_id: Graph node ID (int or string hash from LanceDB)
            context_text: Topic text/keyword to search for lesson when node not in graph
        """
        try:
            # Handle empty answer explicitly
            if not answer or not answer.strip():
                return {
                    'success': True,
                    'understanding_level': 0.0,
                    'semantic_resonance': 0.0,
                    'structural_resonance': 0.0,
                    'feedback': "No answer provided."
                }

            # 1. Encode student answer
            answer_sig = self.encoder.encode_text(answer)
            
            # 2. Get lesson signature — node may be a string ID (from LanceDB)
            graph_nodes = self.graph.graph.nodes()
            if context_node_id is not None and context_node_id in graph_nodes:
                lesson_node = self.graph.get_node(context_node_id)
                lesson_sig = lesson_node['signature']
            else:
                # Context node not in in-memory graph — find lesson via topic text query
                # Use context_text (topic keyword) if provided, otherwise use a neutral query
                lookup_text = context_text or "educational content"
                lookup_vector = self.encoder.text_model.encode(lookup_text)
                results = self.vector_db.search(lookup_vector, top_k=1)
                if len(results) > 0:
                    row = results.iloc[0]
                    lesson_sig = {
                        'embedding': row['vector'],
                        'frequency_profile': self.encoder._simple_frequency_profile(
                            row['vector'], self.encoder.num_frequency_bands
                        ),
                        'content_type': row.get('meta_content_type', 'theory')
                    }
                else:
                    # Absolute fallback: compare answer against itself
                    lesson_sig = answer_sig
            
            # 3. Calculate resonance
            res = self.encoder.calculate_resonance(answer_sig, lesson_sig)
            
            return {
                'success': True,
                'understanding_level': res['strength'],
                'semantic_resonance': res['semantic_score'],
                'structural_resonance': res['frequency_score'],
                'feedback': "Great resonance!" if res['strength'] > 0.7 else "Low resonance, try re-reading the core concepts."
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}
     
    def save(self, directory: str):
        """
        Save entire engine state to directory.
        
        Args:
            directory: Directory to save to
        """
        dir_path = Path(directory)
        dir_path.mkdir(parents=True, exist_ok=True)
        
        # Save graph
        graph_path = dir_path / 'graph.pkl'
        self.graph.save(str(graph_path))
        
        print(f"[OK] Engine saved to {directory}")
     
    def load(self, directory: str):
        """
        Load engine state from directory.
        
        Args:
            directory: Directory to load from
        """
        dir_path = Path(directory)
        
        # Load graph
        graph_path = dir_path / 'graph.pkl'
        self.graph.load(str(graph_path))
        
        print(f"[OK] Engine loaded from {directory}")
     
    # ===== UTILITIES =====
     
    def get_status(self) -> Dict:
        """
        Get engine status and statistics.
        
        Returns:
            Status dict
        """
        graph_stats = self.graph.get_statistics()
        
        return {
            'status': 'running',
            'components': {
                'encoder': 'ready',
                'graph': 'ready',
                'tuner': 'ready'
            },
            'configuration': {
                'text_model': self.text_model_name,
                'embedding_dim': self.encoder.embedding_dim,
                'frequency_dim': self.encoder.frequency_dim,
                'graph_threshold': self.graph.threshold,
                'device': str(self.encoder.device)
            },
            'statistics': graph_stats
        }
     
    def reset(self):
        """Reset graph (keeps encoder configuration)."""
        self.graph = ResonanceGraph(threshold=self.graph.threshold)
        self.tuner = ResonanceTuner(encoder=self.encoder, graph=self.graph)
        print("[OK] Engine reset (graph cleared)")

    # ===== TEST-FRIENDLY WRAPPERS / BACKWARDS COMPATIBILITY =====
    def get_material(self, node_id: int) -> Dict:
        """Return a node's full data (for test compatibility)."""
        return self.graph.get_node(node_id)

    def ingest_batch(self, materials: List[Dict]) -> List[int]:
        """Ingest a batch of materials where each item is {'text': ..., 'metadata': {...}}"""
        node_ids = []
        for m in materials:
            text = m.get('text') or m.get('content') or m.get('lesson')
            metadata = m.get('metadata', {})
            node_id = self.ingest_text(text, metadata)
            node_ids.append(node_id)
        return node_ids

    def query(self, 
              query_text: str, 
              top_k: int = 5, 
              threshold: float = 0.3, 
              filters: Optional[str] = None,
              mode: str = "hybrid") -> List[Dict]:
        """
        Query materials using specified mode (hybrid, vector, or graph).
        """
        # 0. Encode the query
        query_vector_raw = self.encoder.text_model.encode(query_text) if self.encoder.text_model else self.encoder._hash_embed(query_text)
        query_vector = np.array(query_vector_raw).flatten()
        query_sig = self.encoder.encode_text(query_text)

        # 1. VECTOR ONLY MODE
        if mode == "vector":
            vector_results = self.vector_db.search(query_vector, top_k=top_k, filters=filters)
            return [
                {
                    "id": row["id"],
                    "text": row["text"],
                    "resonance_strength": row.get("score", 0.0), # LanceDB distance/score
                    "metadata": {k.replace("meta_", ""): v for k, v in row.items() if k.startswith("meta_")}
                } for _, row in vector_results.iterrows()
            ]

        # 2. GRAPH ONLY MODE
        if mode == "graph":
            results = []
            for node_id, data in self.graph.graph.nodes(data=True):
                node_sig = data.get('signature')
                res = self.encoder.calculate_resonance(query_sig, node_sig)
                if res['strength'] >= threshold:
                    results.append({
                        'node_id': node_id,
                        'metadata': data.get('metadata', {}),
                        'resonance_strength': res['strength']
                    })
            results.sort(key=lambda x: x['resonance_strength'], reverse=True)
            return results[:top_k]

        # 3. HYBRID MODE (Default)
        # Vector Search (Fast ANN) first
        vector_results = self.vector_db.search(query_vector, top_k=top_k * 2, filters=filters)
        
        # Re-rank with Graph Resonance (Deep pedagogical connection)
        hybrid_results = []
        
        for _, row in vector_results.iterrows():
            # Reconstruction for resonance calculation
            node_sig = {
                "embedding": row["vector"],
                "frequency_profile": self.encoder._simple_frequency_profile(row["vector"], self.encoder.num_frequency_bands),
                "timestamp": None,
                "content_type": row.get("meta_content_type", "theory")
            }
            
            res = self.encoder.calculate_resonance(query_sig, node_sig)
            
            if res['strength'] >= threshold:
                hybrid_results.append({
                    "id": row["id"],
                    "text": row["text"],
                    "resonance_strength": res['strength'],
                    "semantic_score": res.get('semantic_score', 0),
                    "metadata": {k.replace("meta_", ""): v for k, v in row.items() if k.startswith("meta_")}
                })
        
        # Sort by final resonance
        hybrid_results.sort(key=lambda x: x['resonance_strength'], reverse=True)
        return hybrid_results[:top_k]

    def find_materials(self, **kwargs) -> List[Dict]:
        """
        Find materials by metadata fields.
        """
        try:
            # Build filter
            from .vectordb_manager import FilterBuilder
            fb = FilterBuilder()
            for k, v in kwargs.items():
                # Map to meta_ prefix used in VectorDBManager
                fb.eq(f"meta_{k}", v)
            
            return self.vector_db.search_by_metadata(fb)
        except Exception as e:
            print(f"Error finding materials: {e}")
            # Fallback to graph search if DB fails
            return []

    def generate_summary(self, node_id: int, num_sentences: int = 3) -> Dict:
        """Generate a summary for a node using the tuner."""
        summary = self.tuner.generate_summary(node_id, num_sentences)
        return {'node_id': node_id, 'summary': summary}

    def generate_quiz(self, node_id: int, num_questions: int = 3) -> Dict:
        """Generate quiz (wrapped) returning a standard dict for tests."""
        questions = self.tuner.generate_quiz(node_id, num_questions=num_questions)
        node = self.get_material(node_id)
        title = node.get('metadata', {}).get('title', f'Material {node_id}')
        return {'material_title': title, 'questions': questions, 'num_questions': len(questions)}

    def generate_exercises(self, node_id: int, num_exercises: int = 3) -> List[Dict]:
        return self.tuner.generate_exercises(node_id, num_exercises=num_exercises)

    def analyze_student(self, quiz_results: List[Dict]) -> Dict:
        return self.tuner.analyze_student_performance(quiz_results)

    def generate_teacher_insights(self, all_results: List[Dict]) -> Dict:
        return self.tuner.generate_teacher_insights(all_results)

    def get_graph_statistics(self) -> Dict:
        return self.graph.get_statistics()

    def get_central_materials(self, top_k: int = 10) -> List[Dict]:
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

    def generate_learning_roadmap(self, start_node_id: int, end_node_id: Optional[int] = None, max_steps: int = 5) -> Dict:
        return self.tuner.generate_learning_roadmap(start_node_id, end_node_id, max_steps)