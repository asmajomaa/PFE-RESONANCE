"""
core/graph.py

Part 2: ResonanceGraph - Storage and Pattern Discovery Layer
Stores encoded materials as nodes and discovers resonance connections.
"""

import networkx as nx
import numpy as np
from typing import Dict, List, Tuple, Optional, Set, Union, Any
import pickle
from pathlib import Path


class ResonanceGraph:
    """
    Graph-based storage for resonance signatures.
    Automatically discovers and creates connections between resonant materials.
    """
    
    def __init__(self, 
                 threshold: float = 0.65,
                 directed: bool = True,
                 supabase_db: Optional[Any] = None):
        """
        Initialize Resonance Graph.
        
        Args:
            threshold: Minimum resonance strength to create edge (0-1)
            directed: Whether graph is directed (True for causality)
            supabase_db: Optional SupabaseDB utility instance for persistence
        """
        self.threshold = threshold
        self.directed = directed
        self.supabase_db = supabase_db

        
        # Create graph
        if directed:
            self.graph = nx.DiGraph()
        else:
            self.graph = nx.Graph()
        
        self.node_counter = 0
        
        print(f"ResonanceGraph initialized:")
        print(f"  Threshold: {threshold}")
        print(f"  Directed: {directed}")
    
    def add_node(self, 
                signature: Dict[str, any],
                resonance_calculator,
                auto_connect: bool = True,
                node_id: Optional[Union[int, str]] = None) -> Union[int, str]:
        """
        Add a material signature as a node and connect to resonant nodes.
        
        Args:
            signature: Material signature from encoder
            resonance_calculator: Calculator to compute resonance strength
            auto_connect: Whether to automatically create edges
            node_id: Optional persistent ID. If None, uses internal counter.
            
        Returns:
            Node ID
        """
        if node_id is None:
            node_id = self.node_counter
            self.node_counter += 1
        
        # Add node with all signature data
        self.graph.add_node(
            node_id,
            signature=signature,
            embedding=signature['embedding'],
            frequency_profile=signature['frequency_profile'],
            metadata=signature.get('metadata', {}),
            type=signature.get('type', 'unknown'),
            timestamp=signature.get('timestamp')
        )
        
        # Auto-connect to existing nodes if enabled
        if auto_connect and len(self.graph.nodes) > 1:
            self._connect_to_existing_nodes(node_id, resonance_calculator)
        
        return node_id
    
    def _connect_to_existing_nodes(self, 
                                   new_node_id: int,
                                   resonance_calculator):
        """
        Calculate resonance to all existing nodes and create edges.
        
        Args:
            new_node_id: ID of newly added node
            resonance_calculator: Calculator instance
        """
        new_signature = self.graph.nodes[new_node_id]['signature']
        
        # Check resonance with all existing nodes (except self)
        for existing_id in self.graph.nodes:
            if existing_id == new_node_id:
                continue
            
            existing_signature = self.graph.nodes[existing_id]['signature']
            
            # Calculate resonance
            resonance = resonance_calculator.calculate_resonance(
                new_signature,
                existing_signature
            )
            
            # Create edge if above threshold
            if resonance['strength'] >= self.threshold:
                self._add_edge(
                    new_node_id,
                    existing_id,
                    resonance
                )
    
    def _add_edge(self, 
                 source_id: int,
                 target_id: int,
                 resonance: Dict[str, any]):
        """
        Add edge with resonance metadata.
        
        Args:
            source_id: Source node ID
            target_id: Target node ID
            resonance: Resonance calculation result
        """
        self.graph.add_edge(
            source_id,
            target_id,
            strength=resonance['strength'],
            semantic_score=resonance['semantic_score'],
            frequency_score=resonance['frequency_score'],
            resonance_type=resonance.get('type', 'semantic'),
            components=resonance.get('components', {})
        )
        
        # Persist edge to Supabase if enabled
        if self.supabase_db:
            try:
                edge_data = {
                    "source_id": int(source_id),
                    "target_id": int(target_id),
                    "weight": float(resonance['strength']),
                    "resonance_type": str(resonance.get('type', 'semantic'))
                }
                self.supabase_db.upsert_edge(edge_data)
            except Exception as e:
                print(f"Failed to persist edge to Supabase: {e}")

    
    def get_node(self, node_id: int) -> Dict[str, any]:
        """
        Get node data by ID.
        
        Args:
            node_id: Node ID
            
        Returns:
            Node data dict
        """
        if node_id not in self.graph.nodes:
            raise ValueError(f"Node {node_id} not found in graph")
        
        return dict(self.graph.nodes[node_id])
    
    def get_node_metadata(self, node_id: int) -> Dict[str, any]:
        """
        Return stored metadata for a node, ensuring content_type is present.
        """
        if node_id not in self.graph.nodes:
            return {}
        data = self.graph.nodes[node_id]
        metadata = dict(data.get('metadata', {}))
        # Ensure content_type key exists
        if 'content_type' not in metadata:
            node_type = data.get('type')
            if node_type is not None:
                metadata['content_type'] = node_type
        return metadata
    
    def get_node_connections(self, node_id: int, reverse: bool = False, min_strength: float = None) -> List[Dict[str, any]]:
        """
        Return connections for a node as a list of dicts with strength and endpoints.
        Args:
            node_id: Node to query
            reverse: If True, return incoming connections; else outgoing
            min_strength: Minimum resonance strength to include
        """
        if min_strength is None:
            min_strength = self.threshold
        connections: List[Dict[str, any]] = []
        if reverse:
            for source, _, data in self.graph.in_edges(node_id, data=True):
                strength = float(data.get('strength', 0.0))
                if strength >= min_strength:
                    connections.append({
                        'source': source,
                        'target': node_id,
                        'strength': strength,
                        'resonance_type': data.get('resonance_type', 'unknown'),
                        'components': data.get('components', {})
                    })
        else:
            for _, target, data in self.graph.out_edges(node_id, data=True):
                strength = float(data.get('strength', 0.0))
                if strength >= min_strength:
                    connections.append({
                        'source': node_id,
                        'target': target,
                        'strength': strength,
                        'resonance_type': data.get('resonance_type', 'unknown'),
                        'components': data.get('components', {})
                    })
        connections.sort(key=lambda c: c['strength'], reverse=True)
        return connections
    
    def get_resonant_nodes(self, 
                          node_id: int,
                          min_strength: float = None,
                          top_k: int = None,
                          reverse: bool = False) -> List[Tuple[int, float]]:
        """
        Find nodes resonating with given node.
        
        Args:
            node_id: Query node ID
            min_strength: Minimum resonance strength (uses threshold if None)
            top_k: Return only top K results
            reverse: If True, return incoming edges instead of outgoing
        
        Returns:
            List of (node_id, strength) tuples, sorted by strength
        """
        if min_strength is None:
            min_strength = self.threshold
        
        resonant = []
        
        # Get edges
        if reverse:
            edges = self.graph.in_edges(node_id, data=True)
            edge_func = lambda e: (e[0], e[2]['strength'])  # source, strength
        else:
            edges = self.graph.out_edges(node_id, data=True)
            edge_func = lambda e: (e[1], e[2]['strength'])  # target, strength
        
        # Filter and collect
        for edge in edges:
            target, strength = edge_func(edge)
            if strength >= min_strength:
                resonant.append((target, strength))
        
        # Sort by strength
        resonant.sort(key=lambda x: x[1], reverse=True)
        
        # Limit to top K
        if top_k:
            resonant = resonant[:top_k]
        
        return resonant
    
    def get_field(self, 
                 node_id: int,
                 hops: int = 2,
                 min_strength: float = None) -> Set[int]:
        """
        Get "field" - neighborhood of nodes within N hops.
        
        Args:
            node_id: Center node ID
            hops: Maximum number of hops
            min_strength: Filter edges by minimum strength
            
        Returns:
            Set of node IDs in the field
        """
        if min_strength is None:
            min_strength = self.threshold
        
        field = {node_id}
        current_frontier = {node_id}
        
        for _ in range(hops):
            next_frontier = set()
            
            for current_node in current_frontier:
                # Get all connected nodes
                for neighbor in self.graph.neighbors(current_node):
                    edge_data = self.graph.edges[current_node, neighbor]
                    
                    if edge_data['strength'] >= min_strength:
                        if neighbor not in field:
                            next_frontier.add(neighbor)
                            field.add(neighbor)
            
            if not next_frontier:
                break
            
            current_frontier = next_frontier
        
        return field
    
    def get_path(self, 
                source_id: int,
                target_id: int,
                weight: str = 'strength') -> List[int]:
        """
        Find path between two nodes (for learning roadmaps).
        
        Args:
            source_id: Start node
            target_id: End node
            weight: Edge attribute to use as weight ('strength' inverted)
            
        Returns:
            List of node IDs forming path, or empty list if no path
        """
        try:
            # NetworkX uses weights where lower is better
            # We invert strength so higher resonance = lower weight
            for u, v, data in self.graph.edges(data=True):
                data['weight'] = 1.0 - data['strength']
            
            path = nx.shortest_path(
                self.graph,
                source=source_id,
                target=target_id,
                weight='weight'
            )
            
            return path
            
        except nx.NetworkXNoPath:
            return []
    
    def get_strongest_connections(self, top_k: int = 10) -> List[Tuple]:
        """
        Get strongest connections in entire graph.
        
        Args:
            top_k: Number of top connections
            
        Returns:
            List of (source, target, strength) tuples
        """
        connections = []
        
        for source, target, data in self.graph.edges(data=True):
            connections.append((source, target, data['strength']))
        
        # Sort by strength
        connections.sort(key=lambda x: x[2], reverse=True)
        
        return connections[:top_k]
    
    def get_central_nodes(self, top_k: int = 10) -> List[Tuple[int, float]]:
        """
        Find most central nodes (hubs with many connections).
        
        Args:
            top_k: Number of top nodes
            
        Returns:
            List of (node_id, centrality_score) tuples
        """
        # Calculate weighted degree centrality
        centrality = {}
        
        for node in self.graph.nodes:
            # Sum of all edge strengths
            out_strength = sum(
                (data['strength'] for _, _, data in self.graph.out_edges(node, data=True)),
                0.0
            )
            in_strength = sum(
                (data['strength'] for _, _, data in self.graph.in_edges(node, data=True)),
                0.0
            )
            
            centrality[node] = float(out_strength + in_strength)
        
        # Sort and return top K
        sorted_nodes = sorted(
            centrality.items(),
            key=lambda x: x[1],
            reverse=True
        )
        
        return sorted_nodes[:top_k]
    
    def query_by_metadata(self, 
                         **filters) -> List[int]:
        """
        Find nodes matching metadata filters.
        
        Args:
            **filters: Metadata key-value pairs to match
            
        Returns:
            List of matching node IDs
        """
        matching = []
        
        for node_id, data in self.graph.nodes(data=True):
            metadata = data.get('metadata', {})
            
            # Check if all filters match
            match = all(
                metadata.get(key) == value
                for key, value in filters.items()
            )
            
            if match:
                matching.append(node_id)
        
        return matching
    
    def get_statistics(self) -> Dict[str, any]:
        """
        Get graph statistics.
        
        Returns:
            Dict with various statistics
        """
        stats = {
            'num_nodes': self.graph.number_of_nodes(),
            'num_edges': self.graph.number_of_edges(),
            'density': nx.density(self.graph),
            'avg_degree': sum(dict(self.graph.degree()).values()) / max(1, self.graph.number_of_nodes())
        }
        
        # Average edge strength
        if self.graph.number_of_edges() > 0:
            strengths = [data['strength'] for _, _, data in self.graph.edges(data=True)]
            stats['avg_edge_strength'] = np.mean(strengths)
            stats['max_edge_strength'] = np.max(strengths)
            stats['min_edge_strength'] = np.min(strengths)
        
        return stats
    
    def get_node_count(self) -> int:
        """Return number of nodes in graph."""
        return self.graph.number_of_nodes()
    
    def get_edge_count(self) -> int:
        """Return number of edges in graph."""
        return self.graph.number_of_edges()
    
    def save(self, filepath: str):
        """
        Save graph to disk.
        
        Args:
            filepath: Path to save file
        """
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, 'wb') as f:
            pickle.dump({
                'graph': self.graph,
                'threshold': self.threshold,
                'directed': self.directed,
                'node_counter': self.node_counter
            }, f)
        
        print(f"Graph saved to {filepath}")
    
        print(f"Graph loaded from {filepath}")
        print(f"  Nodes: {self.graph.number_of_nodes()}")
        print(f"  Edges: {self.graph.number_of_edges()}")

    def load_from_db(self):
        """
        Load graph from Supabase PostgreSQL.
        """
        if not self.supabase_db:
            print("No SupabaseDB instance found. Cannot load from DB.")
            return False
            
        print("Loading pedagogical graph from Supabase...")
        
        # 1. Fetch nodes
        nodes_data = self.supabase_db.get_all_nodes()
        max_id = -1
        for n in nodes_data:
            node_id = n['id']
            # Reconstruct signature for in-memory use
            sig = n.get('resonance_signature', {})
            if 'embedding' not in sig and 'embedding' in n:
                sig['embedding'] = n['embedding']
            
            self.graph.add_node(
                node_id,
                signature=sig,
                metadata=n.get('metadata', {}),
                type=n.get('content_type', 'unknown'),
                created_at=n.get('created_at')
            )
            if isinstance(node_id, int) and node_id > max_id:
                max_id = node_id
        
        # Sync counter
        if max_id >= 0:
            self.node_counter = max_id + 1
            
        # 2. Fetch edges
        edges_data = self.supabase_db.get_all_edges()
        for e in edges_data:
            self.graph.add_edge(
                e['source_id'],
                e['target_id'],
                strength=e['weight'],
                resonance_type=e['resonance_type']
            )
            
        print(f"Graph loaded from DB: {len(nodes_data)} nodes, {len(edges_data)} edges")
        return True

    def sync_to_db(self):
        """
        Bulk sync currently loaded graph to Supabase.
        """
        if not self.supabase_db:
            return False
            
        print("Syncing in-memory graph to Supabase...")
        # (Usually nodes are synced via VectorDBManager, so we focus on edges here)
        for u, v, data in self.graph.edges(data=True):
            edge_data = {
                "source_id": int(u),
                "target_id": int(v),
                "weight": float(data.get('strength', data.get('weight', 0.5))),
                "resonance_type": str(data.get('resonance_type', 'semantic'))
            }
            self.supabase_db.upsert_edge(edge_data)
        return True



# Example usage
if __name__ == "__main__":
    from resonance_calculator import ResonanceCalculator
    import numpy as np
    from datetime import datetime
    
    print("Testing ResonanceGraph\n")
    
    # Initialize
    graph = ResonanceGraph(threshold=0.6)
    calculator = ResonanceCalculator()
    
    # Create dummy signatures
    sig1 = {
        'type': 'chapter',
        'embedding': np.random.randn(384),
        'frequency_profile': np.random.rand(64),
        'timestamp': datetime.now(),
        'metadata': {'title': 'Graph Algorithms', 'type': 'chapter'}
    }
    
    sig2 = {
        'type': 'tp',
        'embedding': sig1['embedding'] + np.random.randn(384) * 0.3,  # Similar
        'frequency_profile': sig1['frequency_profile'] + np.random.rand(64) * 0.2,
        'timestamp': datetime.now(),
        'metadata': {'title': 'BFS Implementation', 'type': 'tp'}
    }
    
    sig3 = {
        'type': 'chapter',
        'embedding': np.random.randn(384),  # Unrelated
        'frequency_profile': np.random.rand(64),
        'timestamp': datetime.now(),
        'metadata': {'title': 'Operating Systems', 'type': 'chapter'}
    }
    
    # Add nodes
    print("Adding nodes...")
    id1 = graph.add_node(sig1, calculator)
    print(f"  Node {id1} added: {sig1['metadata']['title']}")
    
    id2 = graph.add_node(sig2, calculator)
    print(f"  Node {id2} added: {sig2['metadata']['title']}")
    
    id3 = graph.add_node(sig3, calculator)
    print(f"  Node {id3} added: {sig3['metadata']['title']}")
    
    # Check connections
    print(f"\nResonant nodes for node {id1}:")
    resonant = graph.get_resonant_nodes(id1)
    for node_id, strength in resonant:
        node_data = graph.get_node(node_id)
        print(f"  → Node {node_id} ({node_data['metadata']['title']}): {strength:.3f}")
    
    # Get statistics
    print(f"\nGraph statistics:")
    stats = graph.get_statistics()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n✅ ResonanceGraph test complete")
