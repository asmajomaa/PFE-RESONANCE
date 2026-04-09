"""
Resonance Quality Gates - Production Edition
===========================================

Implements an adaptive, observable, and extensible validation system for 
pedagogical intelligence labels with state-of-the-art uncertainty quantification.

Key Enhancements:
- Dynamic cognitive schema configuration
- Learnable contradiction detection
- Multi-metric RAG alignment scoring  
- Comprehensive observability pipeline
- Probabilistic gate decisions with confidence intervals
- Plugin architecture for extensibility
- Enterprise-grade error handling and resilience
"""

from __future__ import annotations

import logging
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Protocol, runtime_checkable
from enum import Enum
import numpy as np
from scipy.spatial.distance import cosine, euclidean
from scipy.stats import entropy
import warnings
from contextlib import contextmanager

# Configure structured logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger("resonance.quality_gates")

class GateDecision(Enum):
    """Probabilistic gate decision outcomes."""
    ACCEPT = "accept"
    REJECT = "reject" 
    REVIEW = "review"  # Borderline cases for human review

@dataclass
class CognitiveSchema:
    """Configurable cognitive dimension schema."""
    dimensions: List[str]
    min_sum: float = 0.8
    max_sum: float = 1.2
    range_min: float = 0.0
    range_max: float = 1.0
    
    def __post_init__(self):
        if not self.dimensions:
            raise ValueError("Cognitive schema must have at least one dimension")
        if self.min_sum > self.max_sum:
            raise ValueError("min_sum cannot be greater than max_sum")

@dataclass
class ValidationResult:
    """Enhanced validation result with probabilistic decisions."""
    decision: GateDecision
    confidence: float  # 0.0 (uncertain) to 1.0 (certain)
    rejection_reason: Optional[str] = None
    diagnostic_details: Optional[Dict[str, Any]] = None
    scores: Optional[Dict[str, float]] = None
    metrics: Optional[Dict[str, float]] = None

@runtime_checkable
class QualityGate(Protocol):
    """Abstract base protocol for quality gates."""
    def validate(self, label_data: Dict[str, float], context: Optional[Dict] = None) -> ValidationResult:
        ...

class MetricsCollector:
    """Observability pipeline for quality gate metrics."""
    
    def __init__(self):
        self.metrics_buffer: List[Dict[str, Any]] = []
        
    def record_gate_result(self, gate_name: str, result: ValidationResult, 
                          label_data: Dict[str, float]):
        """Record structured metrics for monitoring and alerting."""
        metric_entry = {
            "gate_name": gate_name,
            "decision": result.decision.value,
            "confidence": result.confidence,
            "timestamp": np.datetime64('now'),
            "label_entropy": entropy(list(label_data.values())),
            "label_sum": sum(label_data.values()),
            "dimensions": list(label_data.keys())
        }
        
        if result.metrics:
            metric_entry.update(result.metrics)
            
        self.metrics_buffer.append(metric_entry)
        logger.debug(f"Gate {gate_name}: {result.decision.value} (conf: {result.confidence:.3f})")
        
    def get_recent_metrics(self, window_size: int = 1000) -> List[Dict[str, Any]]:
        """Get recent metrics for drift detection and analysis."""
        return self.metrics_buffer[-window_size:]

class SchemaGate:
    """Validates structural integrity with configurable schemas."""
    
    def __init__(self, schema: CognitiveSchema, metrics_collector: MetricsCollector):
        self.schema = schema
        self.metrics = metrics_collector
        
    def validate(self, label_data: Dict[str, float], context: Optional[Dict] = None) -> ValidationResult:
        """Validate against configurable cognitive schema."""
        diagnostics = {}
        metrics = {}
        
        # Check required dimensions
        missing_dims = [dim for dim in self.schema.dimensions if dim not in label_data]
        if missing_dims:
            return ValidationResult(
                decision=GateDecision.REJECT,
                confidence=1.0,
                rejection_reason=f"Missing required dimensions: {missing_dims}",
                diagnostic_details={"missing_dimensions": missing_dims},
                metrics=metrics
            )
        
        # Check value ranges
        out_of_range = {}
        for dim in self.schema.dimensions:
            val = label_data[dim]
            if not (self.schema.range_min <= val <= self.schema.range_max):
                out_of_range[dim] = val
                
        if out_of_range:
            return ValidationResult(
                decision=GateDecision.REJECT,
                confidence=1.0,
                rejection_reason=f"Values out of range [{self.schema.range_min}, {self.schema.range_max}]",
                diagnostic_details={"out_of_range_values": out_of_range},
                metrics=metrics
            )
        
        # Check sum constraint
        total = sum(label_data[dim] for dim in self.schema.dimensions)
        metrics["label_sum"] = total
        
        if not (self.schema.min_sum <= total <= self.schema.max_sum):
            # Determine if this should be rejection or review
            if total < 0.5 or total > 2.0:  # Clearly invalid
                decision = GateDecision.REJECT
                confidence = 0.95
            else:  # Borderline case
                decision = GateDecision.REVIEW
                confidence = 0.6
                
            return ValidationResult(
                decision=decision,
                confidence=confidence,
                rejection_reason=f"Label sum ({total:.3f}) outside valid range [{self.schema.min_sum}, {self.schema.max_sum}]",
                diagnostic_details={
                    "label_sum": total,
                    "expected_range": [self.schema.min_sum, self.schema.max_sum]
                },
                metrics=metrics
            )
        
        # Success case
        return ValidationResult(
            decision=GateDecision.ACCEPT,
            confidence=1.0,
            scores={dim: label_data[dim] for dim in self.schema.dimensions},
            metrics=metrics
        )

class ConsistencyGate:
    """Adaptive contradiction detection with learnable penalties."""
    
    def __init__(self, 
                 consistency_threshold: float = 0.6,
                 metrics_collector: MetricsCollector = None,
                 penalty_matrix: Optional[np.ndarray] = None):
        self.consistency_threshold = consistency_threshold
        self.metrics = metrics_collector or MetricsCollector()
        self.penalty_matrix = penalty_matrix
        
    def _ensure_penalty_matrix(self, dimensions: List[str]) -> np.ndarray:
        """Ensure we have a valid penalty matrix for given dimensions."""
        if self.penalty_matrix is not None:
            if self.penalty_matrix.shape[0] != len(dimensions):
                raise ValueError(f"Penalty matrix shape mismatch: expected {len(dimensions)}, got {self.penalty_matrix.shape[0]}")
            return self.penalty_matrix
            
        # Default penalty matrix based on pedagogical principles
        # Higher penalties for fundamental vs creative contradictions
        default_penalties = {
            ('fundamental', 'creative'): 0.8,
            ('fundamental', 'analytical'): 0.3,
            ('procedural', 'creative'): 0.4,
            ('analytical', 'creative'): 0.2,
            # Add more domain-specific contradictions as needed
        }
        
        n = len(dimensions)
        matrix = np.zeros((n, n))
        dim_to_idx = {dim: i for i, dim in enumerate(dimensions)}
        
        for (dim1, dim2), penalty in default_penalties.items():
            if dim1 in dim_to_idx and dim2 in dim_to_idx:
                i, j = dim_to_idx[dim1], dim_to_idx[dim2]
                matrix[i][j] = matrix[j][i] = penalty
                
        return matrix
    
    def validate(self, label_data: Dict[str, float], context: Optional[Dict] = None) -> ValidationResult:
        """Detect contradictions with proper pairwise scoring."""
        dimensions = list(label_data.keys())
        scores = np.array([label_data[dim] for dim in dimensions])
        penalty_matrix = self._ensure_penalty_matrix(dimensions)
        
        # Calculate contradiction score properly (avoid double counting)
        contradiction_score = 0.0
        contradiction_details = {}
        
        for i in range(len(dimensions)):
            for j in range(i + 1, len(dimensions)):  # Only upper triangle
                activation_product = scores[i] * scores[j]
                penalty = penalty_matrix[i][j]
                contribution = activation_product * penalty
                contradiction_score += contribution
                
                if contribution > 0.1:  # Significant contradiction
                    contradiction_details[f"{dimensions[i]}_vs_{dimensions[j]}"] = {
                        "score1": float(scores[i]),
                        "score2": float(scores[j]),
                        "penalty": float(penalty),
                        "contribution": float(contribution)
                    }
        
        metrics = {"contradiction_score": contradiction_score}
        
        # Adaptive decision making
        if contradiction_score > self.consistency_threshold:
            if contradiction_score > self.consistency_threshold * 1.5:
                decision = GateDecision.REJECT
                confidence = min(0.95, contradiction_score / 2.0)
            else:
                decision = GateDecision.REVIEW
                confidence = 0.7
        else:
            decision = GateDecision.ACCEPT
            confidence = max(0.8, 1.0 - contradiction_score)
            
        if decision != GateDecision.ACCEPT:
            return ValidationResult(
                decision=decision,
                confidence=confidence,
                rejection_reason=f"Contradiction score ({contradiction_score:.3f}) exceeds threshold ({self.consistency_threshold})",
                diagnostic_details={
                    "contradiction_score": float(contradiction_score),
                    "threshold": self.consistency_threshold,
                    "significant_contradictions": contradiction_details
                },
                metrics=metrics
            )
            
        return ValidationResult(
            decision=GateDecision.ACCEPT,
            confidence=confidence,
            scores=label_data.copy(),
            metrics=metrics
        )

class RAGAlignmentGate:
    """Multi-metric alignment scoring with uncertainty quantification."""
    
    def __init__(self, 
                 alignment_threshold: float = 0.4,
                 metrics_collector: MetricsCollector = None,
                 distance_weights: Optional[Dict[str, float]] = None):
        self.alignment_threshold = alignment_threshold
        self.metrics = metrics_collector or MetricsCollector()
        self.distance_weights = distance_weights or {
            "cosine": 0.4,
            "euclidean_normalized": 0.3, 
            "kl_divergence": 0.2,
            "wasserstein": 0.1
        }
        
    def _safe_json_load(self, data: Any) -> Optional[Dict]:
        """Safely load JSON data with proper error handling."""
        if isinstance(data, dict):
            return data
        if isinstance(data, str):
            try:
                return json.loads(data)
            except (json.JSONDecodeError, TypeError) as e:
                logger.warning(f"Failed to parse JSON label: {e}")
                return None
        return None
    
    def _calculate_kl_divergence(self, p: np.ndarray, q: np.ndarray) -> float:
        """Calculate KL divergence with numerical stability."""
        # Add small epsilon to avoid log(0)
        eps = 1e-10
        p_safe = np.clip(p, eps, 1.0)
        q_safe = np.clip(q, eps, 1.0)
        return np.sum(p_safe * np.log(p_safe / q_safe))
    
    def _calculate_wasserstein_distance(self, p: np.ndarray, q: np.ndarray) -> float:
        """Calculate 1D Wasserstein distance (Earth Mover's Distance)."""
        # Normalize to probability distributions
        p_norm = p / (np.sum(p) + 1e-10)
        q_norm = q / (np.sum(q) + 1e-10)
        
        # Cumulative distributions
        p_cumsum = np.cumsum(p_norm)
        q_cumsum = np.cumsum(q_norm)
        
        return np.sum(np.abs(p_cumsum - q_cumsum))
    
    def validate(self, label_data: Dict[str, float], context: Optional[Dict] = None) -> ValidationResult:
        """Multi-metric alignment validation with comprehensive scoring."""
        rag_neighbors = context.get("rag_neighbors", []) if context else []
        
        if not rag_neighbors:
            return ValidationResult(
                decision=GateDecision.ACCEPT,
                confidence=0.9,  # High confidence when no neighbors available
                scores=label_data.copy()
            )
        
        # Extract valid gold labels
        gold_labels = []
        dims = list(label_data.keys())
        
        for neighbor in rag_neighbors:
            labels = neighbor.get("labels", {})
            parsed_labels = self._safe_json_load(labels)
            
            if parsed_labels and all(dim in parsed_labels for dim in dims):
                gold_labels.append([parsed_labels[dim] for dim in dims])
        
        if not gold_labels:
            return ValidationResult(
                decision=GateDecision.ACCEPT,
                confidence=0.85,
                scores=label_data.copy()
            )
        
        mean_gold = np.mean(gold_labels, axis=0)
        current_label = np.array([label_data[dim] for dim in dims])
        
        # Calculate multiple distance metrics
        distances = {}
        
        # Cosine distance
        cos_dist = cosine(mean_gold, current_label)
        distances["cosine"] = float(cos_dist)
        
        # Normalized Euclidean distance
        mean_gold_norm = mean_gold / (np.linalg.norm(mean_gold) + 1e-10)
        current_norm = current_label / (np.linalg.norm(current_label) + 1e-10)
        euclid_norm_dist = euclidean(mean_gold_norm, current_norm)
        distances["euclidean_normalized"] = float(euclid_norm_dist)
        
        # KL Divergence (requires non-negative values)
        if np.all(mean_gold >= 0) and np.all(current_label >= 0):
            kl_dist = self._calculate_kl_divergence(mean_gold, current_label)
            distances["kl_divergence"] = float(kl_dist)
        
        # Wasserstein distance
        wass_dist = self._calculate_wasserstein_distance(mean_gold, current_label)
        distances["wasserstein"] = float(wass_dist)
        
        # Weighted ensemble distance
        ensemble_distance = 0.0
        total_weight = 0.0
        
        for metric_name, weight in self.distance_weights.items():
            if metric_name in distances:
                ensemble_distance += distances[metric_name] * weight
                total_weight += weight
        
        if total_weight > 0:
            ensemble_distance /= total_weight
        else:
            ensemble_distance = distances.get("cosine", 1.0)
        
        metrics = {
            "ensemble_distance": ensemble_distance,
            **{f"distance_{k}": v for k, v in distances.items()}
        }
        
        # Adaptive decision based on ensemble distance
        if ensemble_distance > self.alignment_threshold:
            if ensemble_distance > self.alignment_threshold * 1.5:
                decision = GateDecision.REJECT
                confidence = min(0.9, 1.0 - (ensemble_distance - self.alignment_threshold))
            else:
                decision = GateDecision.REVIEW
                confidence = 0.65
        else:
            decision = GateDecision.ACCEPT
            confidence = max(0.75, 1.0 - ensemble_distance)
        
        if decision != GateDecision.ACCEPT:
            return ValidationResult(
                decision=decision,
                confidence=confidence,
                rejection_reason=f"Ensemble alignment distance ({ensemble_distance:.3f}) exceeds threshold ({self.alignment_threshold})",
                diagnostic_details={
                    "ensemble_distance": float(ensemble_distance),
                    "threshold": self.alignment_threshold,
                    "individual_distances": distances,
                    "gold_neighbors_count": len(gold_labels)
                },
                metrics=metrics
            )
            
        return ValidationResult(
            decision=GateDecision.ACCEPT,
            confidence=confidence,
            scores=label_data.copy(),
            metrics=metrics
        )

class AdaptiveQualityGateValidator:
    """Production-grade quality gate validator with observability and extensibility."""
    
    def __init__(self, 
                 cognitive_schema: Optional[CognitiveSchema] = None,
                 consistency_threshold: float = 0.6,
                 alignment_threshold: float = 0.4,
                 auto_review_threshold: float = 0.7):
        """
        Initialize with production-grade defaults.
        
        Args:
            cognitive_schema: Configurable schema (defaults to standard pedagogical dimensions)
            consistency_threshold: Contradiction threshold
            alignment_threshold: RAG alignment threshold  
            auto_review_threshold: Confidence threshold below which samples go to human review
        """
        self.cognitive_schema = cognitive_schema or CognitiveSchema(
            dimensions=["fundamental", "procedural", "analytical", "applicative", "creative"]
        )
        self.consistency_threshold = consistency_threshold
        self.alignment_threshold = alignment_threshold
        self.auto_review_threshold = auto_review_threshold
        
        # Observability pipeline
        self.metrics_collector = MetricsCollector()
        
        # Initialize gates with shared metrics collector
        self.schema_gate = SchemaGate(self.cognitive_schema, self.metrics_collector)
        self.consistency_gate = ConsistencyGate(
            consistency_threshold, self.metrics_collector
        )
        self.rag_alignment_gate = RAGAlignmentGate(
            alignment_threshold, self.metrics_collector
        )
        
        # Gate execution order (most expensive last)
        self.gates = [
            ("schema", self.schema_gate),
            ("consistency", self.consistency_gate), 
            ("rag_alignment", self.rag_alignment_gate)
        ]
        
        logger.info("Intialized AdaptiveQualityGateValidator with production configuration")
        
    def validate(self, 
                label_data: Dict[str, float], 
                rag_neighbors: Optional[List[Dict]] = None) -> ValidationResult:
        """
        Run all quality gates with comprehensive observability.
        
        Returns:
            ValidationResult with probabilistic decision and full diagnostics
        """
        context = {"rag_neighbors": rag_neighbors} if rag_neighbors else None
        
        # Execute gates in order
        for gate_name, gate in self.gates:
            try:
                result = gate.validate(label_data, context)
                self.metrics_collector.record_gate_result(gate_name, result, label_data)
                
                # Short-circuit on hard rejections
                if result.decision == GateDecision.REJECT:
                    return result
                    
                # Continue to next gate for accepts and reviews
                if result.decision == GateDecision.ACCEPT:
                    continue
                    
            except Exception as e:
                logger.error(f"Gate {gate_name} failed with exception: {e}")
                # Fail-safe: reject on gate failure
                return ValidationResult(
                    decision=GateDecision.REJECT,
                    confidence=0.0,
                    rejection_reason=f"Gate {gate_name} internal error",
                    diagnostic_details={"error": str(e)}
                )
        
        # Final decision logic after all gates pass
        final_scores = label_data.copy()
        final_metrics = {}
        
        # Aggregate confidence from all gates
        gate_confidences = []
        for gate_name, _ in self.gates:
            # Get most recent metric for this gate
            recent_metrics = self.metrics_collector.get_recent_metrics(1)
            if recent_metrics and recent_metrics[0]["gate_name"] == gate_name:
                gate_confidences.append(recent_metrics[0].get("confidence", 0.5))
        
        if gate_confidences:
            avg_confidence = np.mean(gate_confidences)
        else:
            avg_confidence = 0.8  # Default confidence
            
        # Apply auto-review threshold
        if avg_confidence < self.auto_review_threshold:
            final_decision = GateDecision.REVIEW
        else:
            final_decision = GateDecision.ACCEPT
            
        return ValidationResult(
            decision=final_decision,
            confidence=float(avg_confidence),
            scores=final_scores,
            metrics=final_metrics
        )
    
    def get_system_metrics(self) -> Dict[str, Any]:
        """Get comprehensive system metrics for monitoring."""
        recent_metrics = self.metrics_col