"""
Resonance Quality Auditor Module
================================
Monitors domain-level node quality and graph structural integrity.
Exposes Prometheus metrics for real-time monitoring of resonance score (omega_rd).
"""

import logging
from typing import Dict, Any, List, Tuple
import numpy as np
import networkx as nx
from prometheus_client import Gauge, REGISTRY

logger = logging.getLogger("quality_auditor")

class DomainVerifier:
    """Validates node concept text, metadata structure, taxonomy distributions, and difficulties."""
    
    def __init__(self, min_len: int = 5, max_len: int = 100000):
        self.min_len = min_len
        self.max_len = max_len

    def verify_node(self, graph: Any, node_id: int) -> Dict[str, Any]:
        """Verify the domain metrics for a single node in the graph."""
        anomalies = []
        
        # 1. Retrieve metadata
        meta = {}
        if hasattr(graph, "metadata") and node_id < len(graph.metadata):
            meta = graph.metadata[node_id] or {}
            
        # 2. Retrieve concept text
        text = meta.get("_raw_text", "")
        if not text and hasattr(graph, "primary_concepts") and node_id < len(graph.primary_concepts):
            text = graph.primary_concepts[node_id] or ""
            
        # Length check
        if not text or len(text) < self.min_len:
            anomalies.append("length_underflow")
        elif len(text) > self.max_len:
            anomalies.append("length_overflow")
            
        # 3. Readability & Text Heuristics
        if text:
            # Check for high ratio of non-ascii characters
            non_ascii = len([c for c in text if ord(c) > 127])
            if len(text) > 0 and (non_ascii / len(text)) > 0.3:
                anomalies.append("high_non_ascii_ratio")
                
            # Word length heuristics (look for massive spacing/token issues)
            words = text.split()
            if len(words) > 5:
                avg_word_len = sum(len(w) for w in words) / len(words)
                if avg_word_len > 25:
                    anomalies.append("abnormal_word_length")
            elif len(text) > 50:
                anomalies.append("missing_whitespace_structure")

        # 4. Educational structure checking
        has_formula = "$" in text or "\\" in text or "sqrt" in text or "=" in text
        has_headers = "#" in text or "\n" in text
        has_list = "-" in text or "*" in text or any(f"{i}." in text for i in range(1, 5))
        
        # Check dominant band
        dominant_band = None
        if hasattr(graph, "primary_concepts") and node_id < len(graph.primary_concepts):
            dominant_band = graph.primary_concepts[node_id]
        if not dominant_band and meta.get("resonance_band"):
            dominant_band = meta.get("resonance_band")
            
        # If node belongs to complex cognitive bands, check formatting structures
        if dominant_band in ["procedural", "analytical", "applicative"] and text:
            if not (has_formula or has_headers or has_list):
                anomalies.append("missing_educational_markers")

        # 5. Taxonomy/Band distribution validity
        concept_dist = None
        if hasattr(graph, "concept_distributions") and node_id < len(graph.concept_distributions):
            concept_dist = graph.concept_distributions[node_id]
            
        if concept_dist:
            expected_keys = {"fundamental", "procedural", "analytical", "applicative", "creative"}
            missing_keys = expected_keys - set(concept_dist.keys())
            if missing_keys:
                anomalies.append("missing_taxonomy_keys")
            else:
                sum_scores = 0.0
                out_of_bounds = False
                for k in expected_keys:
                    val = concept_dist.get(k, 0.0)
                    if not (0.0 <= val <= 1.0):
                        out_of_bounds = True
                    sum_scores += val
                
                if out_of_bounds:
                    anomalies.append("taxonomy_values_out_of_bounds")
                if abs(sum_scores - 1.0) > 0.15:  # Allow small epsilon tolerance
                    anomalies.append("taxonomy_sum_not_one")
        else:
            anomalies.append("missing_taxonomy_distribution")
            
        # 6. Difficulty validity
        # Resonance Graph difficulty is optionally stored in storage or metadata
        difficulty = meta.get("difficulty")
        if difficulty is not None:
            if not (0.0 <= difficulty <= 10.0):
                anomalies.append("difficulty_out_of_bounds")

        return {
            "node_id": node_id,
            "is_valid": len(anomalies) == 0,
            "anomalies": anomalies
        }


class DatabaseVerifier:
    """Analyzes the graph representation's structural integrity."""
    
    def verify_structure(self, graph: Any) -> Dict[str, Any]:
        """Scan the graph structure for orphans, self-loops, invalid edges, and connectivity."""
        total_nodes = graph.get_node_count()
        
        orphans = []
        self_loops = []
        invalid_edges = []
        total_edges = 0
        
        # Track edge counts manually in case we don't rely entirely on nx_graph
        out_degrees = {i: 0 for i in range(total_nodes)}
        in_degrees = {i: 0 for i in range(total_nodes)}
        
        for u in range(total_nodes):
            edges_list = graph.edges.get(u, []) if hasattr(graph, "edges") else []
            for edge in edges_list:
                v = edge["target"]
                weight = edge.get("strength", edge.get("weight", 0.5))
                
                # Self loop check
                if u == v:
                    self_loops.append((u, v))
                
                # Weight range check
                if not (0.0 <= weight <= 1.0):
                    invalid_edges.append((u, v, weight))
                
                out_degrees[u] += 1
                if v < total_nodes:
                    in_degrees[v] += 1
                    total_edges += 1

        # Orphans: degree (in + out) == 0
        for i in range(total_nodes):
            if in_degrees[i] == 0 and out_degrees[i] == 0:
                orphans.append(i)

        # Disconnected components (Weakly connected in directed graph)
        disconnected_components = 0
        nx_g = graph.graph
        if len(nx_g) > 0:
            try:
                disconnected_components = nx.number_weakly_connected_components(nx_g)
            except Exception as e:
                logger.warning(f"Error computing weakly connected components: {e}")
                # Simple fallback: if there are orphans, components > 1
                disconnected_components = len(orphans) + 1 if len(orphans) > 0 else 1
        else:
            disconnected_components = 0

        return {
            "orphans": orphans,
            "self_loops": self_loops,
            "invalid_edges": invalid_edges,
            "disconnected_components": disconnected_components,
            "total_edges": total_edges
        }


class QualityAuditor:
    """Computes the harmonic resonance quality score omega_rd and logs alerts."""
    
    def __init__(self, score_threshold: float = 0.70):
        self.score_threshold = score_threshold
        self.domain_verifier = DomainVerifier()
        self.db_verifier = DatabaseVerifier()
        
        # Safe registration of Prometheus metrics to prevent duplicate registration crashes
        self.metric_resonance_score = self._get_or_create_gauge("resonance_score", "Harmonic resonance quality score")
        self.metric_domain_anomaly_rate = self._get_or_create_gauge("domain_anomaly_rate", "Rate of domain-level node anomalies")
        self.metric_structural_anomaly_rate = self._get_or_create_gauge("structural_anomaly_rate", "Rate of structural graph anomalies")
        self.metric_orphans_count = self._get_or_create_gauge("orphans_count", "Number of orphaned nodes in the graph")
        self.metric_self_loops_count = self._get_or_create_gauge("self_loops_count", "Number of self-loop edges in the graph")
        self.metric_invalid_edges_count = self._get_or_create_gauge("invalid_edges_count", "Number of edges with invalid weights")
        self.metric_disconnected_components = self._get_or_create_gauge("disconnected_components", "Number of weakly connected components in the graph")
        self.metric_total_nodes = self._get_or_create_gauge("total_nodes", "Total number of nodes in the graph")
        self.metric_total_edges = self._get_or_create_gauge("total_edges", "Total number of edges in the graph")

    def _get_or_create_gauge(self, name: str, documentation: str) -> Gauge:
        """Fetch metric from registry if it exists, otherwise create it."""
        if name in REGISTRY._names_to_collectors:
            collector = REGISTRY._names_to_collectors[name]
            if isinstance(collector, Gauge):
                return collector
        return Gauge(name, documentation)

    def run_audit(self, graph: Any) -> Dict[str, Any]:
        """Perform a complete audit on the resonance graph and update metrics."""
        total_nodes = graph.get_node_count()
        
        # 1. Run Domain Checks
        invalid_nodes_list = []
        node_anomalies_map = {}
        
        for i in range(total_nodes):
            res = self.domain_verifier.verify_node(graph, i)
            if not res["is_valid"]:
                invalid_nodes_list.append(i)
                node_anomalies_map[i] = res["anomalies"]
                
        domain_anomaly_rate = len(invalid_nodes_list) / total_nodes if total_nodes > 0 else 0.0
        
        # 2. Run Structural Checks
        struct_res = self.db_verifier.verify_structure(graph)
        orphans = struct_res["orphans"]
        self_loops = struct_res["self_loops"]
        invalid_edges = struct_res["invalid_edges"]
        disconnected_components = struct_res["disconnected_components"]
        total_edges = struct_res["total_edges"]
        
        # 3. Compute Structural Anomaly Rate
        # Formula: (Orphans + Self-Loops + Invalid Edges) / (Total Nodes + Total Edges + 1)
        numerator = len(orphans) + len(self_loops) + len(invalid_edges)
        denominator = total_nodes + total_edges + 1
        structural_anomaly_rate = numerator / denominator
        
        # 4. Compute Harmonic Resonance Score omega_rd
        omega_rd = (1.0 - domain_anomaly_rate) * (1.0 - structural_anomaly_rate)
        omega_rd = float(np.clip(omega_rd, 0.0, 1.0))
        
        # 5. Expose metrics to Prometheus
        self.metric_resonance_score.set(omega_rd)
        self.metric_domain_anomaly_rate.set(domain_anomaly_rate)
        self.metric_structural_anomaly_rate.set(structural_anomaly_rate)
        self.metric_orphans_count.set(len(orphans))
        self.metric_self_loops_count.set(len(self_loops))
        self.metric_invalid_edges_count.set(len(invalid_edges))
        self.metric_disconnected_components.set(disconnected_components)
        self.metric_total_nodes.set(total_nodes)
        self.metric_total_edges.set(total_edges)
        
        # 6. Raise Alerts / Log warning if below threshold
        status = "healthy"
        if omega_rd < self.score_threshold:
            status = "degraded"
            logger.warning(
                f"Resonance Score Audit Alert: Harmonic resonance score (omega_rd={omega_rd:.4f}) "
                f"fell below threshold {self.score_threshold:.2f}! Graph is degraded."
            )
            
        return {
            "resonance_score": omega_rd,
            "domain_anomaly_rate": domain_anomaly_rate,
            "structural_anomaly_rate": structural_anomaly_rate,
            "total_nodes": total_nodes,
            "total_edges": total_edges,
            "invalid_domain_nodes": invalid_nodes_list,
            "node_anomalies": node_anomalies_map,
            "orphans": orphans,
            "self_loops": self_loops,
            "invalid_edges": invalid_edges,
            "disconnected_components": disconnected_components,
            "status": status
        }
