import torch
import torch.nn as nn
import torch.nn.functional as F
import torch.optim as optim
import numpy as np
import json
import logging
from typing import Dict, List, Any, Optional, Union, Tuple, NamedTuple
from abc import ABC, abstractmethod
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

logger = logging.getLogger(__name__)

class CalibrationConfig(BaseModel):
    """Calibration pipeline configuration"""
    model_config = ConfigDict(
        populate_by_name=True,
        validate_assignment=True,
        extra='ignore'
    )
    
    enabled: bool = True
    method: str = Field("isotonic", pattern="^(temperature|platt|isotonic|ensemble)$")
    validation_split: float = Field(0.2, ge=0.1, le=0.5)
    max_calibration_samples: int = Field(10_000, ge=1000, le=100_000)
    temperature_lr: float = Field(0.01, ge=0.001, le=0.1)
    temperature_epochs: int = Field(100, ge=10, le=500)
    ece_bins: int = Field(15, ge=5, le=50)
    calibration_temperature: float = Field(1.0, ge=0.1, le=10.0)
    rejection_threshold: Optional[float] = Field(None, ge=0.0, le=1.0)
    mc_dropout_samples: int = Field(10, ge=1, le=50) # Bayesian uncertainty parameter

class CalibrationMetrics(NamedTuple):
    """Calibration evaluation metrics"""
    ece: float  # Expected Calibration Error
    mce: float  # Maximum Calibration Error
    nll: float  # Negative Log-Likelihood
    brier: float  # Brier Score
    reliability_diagram: Dict[str, List[float]]

class BaseCalibrator(ABC):
    """Abstract base class for calibration methods"""
    
    @abstractmethod
    def fit(self, logits: np.ndarray, labels: np.ndarray) -> None:
        """Fit calibration on validation set"""
        pass
    
    @abstractmethod
    def calibrate(self, logits: np.ndarray) -> np.ndarray:
        """Apply calibration to logits"""
        pass
    
    @abstractmethod
    def get_params(self) -> Dict[str, Any]:
        """Get calibration parameters"""
        pass

class TemperatureScaling(BaseCalibrator):
    """
    Temperature Scaling calibration (Guo et al., 2017).
    Single scalar temperature to soften softmax.
    """
    
    def __init__(self, device: str = 'cpu', lr: float = 0.01, max_iter: int = 100):
        self.device = device
        self.lr = lr
        self.max_iter = max_iter
        self.temperature = nn.Parameter(torch.ones(1, device=device))
        self.fitted = False
    
    def fit(self, logits: np.ndarray, labels: np.ndarray) -> None:
        logits_tensor = torch.FloatTensor(logits).to(self.device)
        labels_tensor = torch.LongTensor(labels).to(self.device)
        
        optimizer = optim.LBFGS([self.temperature], lr=self.lr, max_iter=self.max_iter)
        
        def eval_loss():
            optimizer.zero_grad()
            loss = F.cross_entropy(logits_tensor / self.temperature, labels_tensor)
            loss.backward()
            return loss
        
        optimizer.step(eval_loss)
        self.fitted = True
        logger.info(f"Temperature scaling fitted: T={self.temperature.item():.4f}")
    
    def calibrate(self, logits: np.ndarray) -> np.ndarray:
        if not self.fitted:
            return logits
        
        with torch.no_grad():
            logits_tensor = torch.FloatTensor(logits).to(self.device)
            calibrated = logits_tensor / self.temperature
            return calibrated.cpu().numpy()
    
    def get_params(self) -> Dict[str, Any]:
        return {
            'method': 'temperature_scaling',
            'temperature': float(self.temperature.item()),
            'fitted': self.fitted
        }

class PlattScaling(BaseCalibrator):
    """
    Platt Scaling (logistic regression on logits).
    """
    
    def __init__(self):
        self.model = LogisticRegression(max_iter=1000, C=1.0)
        self.fitted = False
    
    def fit(self, logits: np.ndarray, labels: np.ndarray) -> None:
        probs = self._softmax(logits)
        confidences = np.max(probs, axis=1)
        predictions = np.argmax(logits, axis=1)
        correct = (predictions == labels).astype(int)
        
        self.model.fit(confidences.reshape(-1, 1), correct)
        self.fitted = True
        logger.info(f"Platt scaling fitted: coef={self.model.coef_[0][0]:.4f}")
    
    def calibrate(self, logits: np.ndarray) -> np.ndarray:
        if not self.fitted:
            return logits
        
        probs = self._softmax(logits)
        confidences = np.max(probs, axis=1)
        calibrated_conf = self.model.predict_proba(confidences.reshape(-1, 1))[:, 1]
        
        scale = calibrated_conf / (confidences + 1e-10)
        return logits * scale[:, np.newaxis]
    
    def get_params(self) -> Dict[str, Any]:
        return {
            'method': 'platt_scaling',
            'coef': float(self.model.coef_[0][0]) if self.fitted else None,
            'intercept': float(self.model.intercept_[0]) if self.fitted else None,
            'fitted': self.fitted
        }
    
    @staticmethod
    def _softmax(x: np.ndarray) -> np.ndarray:
        exp_x = np.exp(x - np.max(x, axis=-1, keepdims=True))
        return exp_x / np.sum(exp_x, axis=-1, keepdims=True)

class IsotonicCalibration(BaseCalibrator):
    """
    Isotonic Regression calibration (non-parametric).
    """
    
    def __init__(self):
        self.model = IsotonicRegression(out_of_bounds='clip')
        self.fitted = False
    
    def fit(self, logits: np.ndarray, labels: np.ndarray) -> None:
        probs = self._softmax(logits)
        confidences = np.max(probs, axis=1)
        predictions = np.argmax(logits, axis=1)
        correct = (predictions == labels).astype(int)
        
        self.model.fit(confidences, correct)
        self.fitted = True
        logger.info("Isotonic regression calibrated: Robust non-linear probability mapping active")
    
    def calibrate(self, logits: np.ndarray) -> np.ndarray:
        if not self.fitted:
            return logits
        
        probs = self._softmax(logits)
        confidences = np.max(probs, axis=1)
        calibrated_conf = self.model.predict(confidences)
        
        scale = calibrated_conf / (confidences + 1e-10)
        return logits * scale[:, np.newaxis]
    
    def get_params(self) -> Dict[str, Any]:
        return {
            'method': 'isotonic',
            'fitted': self.fitted
        }
    
    @staticmethod
    def _softmax(x: np.ndarray) -> np.ndarray:
        exp_x = np.exp(x - np.max(x, axis=-1, keepdims=True))
        return exp_x / np.sum(exp_x, axis=-1, keepdims=True)

class EnsembleCalibrator(BaseCalibrator):
    """
    Ensemble of calibration methods with learned weights.
    """
    
    def __init__(self, device: str = 'cpu'):
        self.calibrators = [
            TemperatureScaling(device=device),
            PlattScaling(),
            IsotonicCalibration()
        ]
        self.weights = np.ones(len(self.calibrators)) / len(self.calibrators)
        self.fitted = False
    
    def fit(self, logits: np.ndarray, labels: np.ndarray) -> None:
        split = int(0.8 * len(logits))
        train_logits, val_logits = logits[:split], logits[split:]
        train_labels, val_labels = labels[:split], labels[split:]
        
        for cal in self.calibrators:
            cal.fit(train_logits, train_labels)
        
        nlls = []
        for cal in self.calibrators:
            cal_logits = cal.calibrate(val_logits)
            probs = self._softmax(cal_logits)
            nll = -np.log(probs[np.arange(len(val_labels)), val_labels] + 1e-10).mean()
            nlls.append(nll)
        
        inv_nlls = 1 / (np.array(nlls) + 1e-10)
        self.weights = inv_nlls / inv_nlls.sum()
        self.fitted = True
        logger.info(f"Ensemble fitted with weights: {self.weights}")
    
    def calibrate(self, logits: np.ndarray) -> np.ndarray:
        if not self.fitted:
            return logits
        
        calibrated = np.zeros_like(logits)
        for cal, weight in zip(self.calibrators, self.weights):
            calibrated += weight * cal.calibrate(logits)
        return calibrated
    
    def get_params(self) -> Dict[str, Any]:
        return {
            'method': 'ensemble',
            'weights': self.weights.tolist(),
            'component_params': [cal.get_params() for cal in self.calibrators],
            'fitted': self.fitted
        }
    
    @staticmethod
    def _softmax(x: np.ndarray) -> np.ndarray:
        exp_x = np.exp(x - np.max(x, axis=-1, keepdims=True))
        return exp_x / np.sum(exp_x, axis=-1, keepdims=True)

class CalibrationPipeline:
    """
    Comprehensive calibration pipeline with evaluation.
    """
    
    def __init__(self, config: CalibrationConfig, device: str = 'cpu', num_classes: int = 5):
        self.config = config
        self.device = device
        self.num_classes = num_classes
        self.calibrator: Optional[BaseCalibrator] = None
        self.calibration_stats: Optional[CalibrationMetrics] = None
        self._fitted = False
        
        self._validation_logits: List[np.ndarray] = []
        self._validation_labels: List[int] = []
    
    @property
    def fitted(self) -> bool:
        return self._fitted

    def _create_calibrator(self) -> BaseCalibrator:
        if self.config.method == 'temperature':
            return TemperatureScaling(
                device=self.device,
                lr=self.config.temperature_lr,
                max_iter=self.config.temperature_epochs
            )
        elif self.config.method == 'platt':
            return PlattScaling()
        elif self.config.method == 'isotonic':
            return IsotonicCalibration()
        elif self.config.method == 'ensemble':
            return EnsembleCalibrator(device=self.device)
        else:
            raise ValueError(f"Unknown calibration method: {self.config.method}")
    
    def collect_validation_data(self, logits: np.ndarray, label: int) -> None:
        if not self.config.enabled or self._fitted:
            return
        
        if len(self._validation_logits) < self.config.max_calibration_samples:
            self._validation_logits.append(logits)
            self._validation_labels.append(label)
    
    def fit(self, logits_pre: Optional[np.ndarray] = None, labels_pre: Optional[np.ndarray] = None) -> CalibrationMetrics:
        if not self.config.enabled:
            raise RuntimeError("Calibration not enabled")
        
        if logits_pre is not None and labels_pre is not None:
            logits = logits_pre
            labels = labels_pre
        else:
            if not self._validation_logits:
                raise RuntimeError("No validation data collected and no pre-computed data provided")
            logits = np.stack(self._validation_logits)
            labels = np.array(self._validation_labels)
        
        split_idx = int(len(logits) * (1 - self.config.validation_split))
        cal_logits, eval_logits = logits[:split_idx], logits[split_idx:]
        cal_labels, eval_labels = labels[:split_idx], labels[split_idx:]
        
        self.calibrator = self._create_calibrator()
        self.calibrator.fit(cal_logits, cal_labels)
        
        self.calibration_stats = self._evaluate_calibration(eval_logits, eval_labels)
        self._fitted = True
        
        logger.info(f"Calibration fitted: ECE={self.calibration_stats.ece:.4f}, MCE={self.calibration_stats.mce:.4f}")
        
        self._validation_logits.clear()
        self._validation_labels.clear()
        
        return self.calibration_stats
    
    def calibrate(self, logits: np.ndarray) -> Tuple[np.ndarray, Dict[str, Any]]:
        if not self.config.enabled or not self._fitted or self.calibrator is None:
            return logits, {'calibrated': False, 'method': 'none'}
        
        calibrated = self.calibrator.calibrate(logits)
        metadata = {
            'calibrated': True,
            'method': self.config.method,
            'params': self.calibrator.get_params(),
            'ece': self.calibration_stats.ece if self.calibration_stats else None
        }
        return calibrated, metadata
    
    def _evaluate_calibration(self, logits: np.ndarray, labels: np.ndarray) -> CalibrationMetrics:
        probs = self._softmax(logits)
        confidences = np.max(probs, axis=1)
        predictions = np.argmax(logits, axis=1)
        accuracies = (predictions == labels).astype(float)
        
        bin_boundaries = np.linspace(0, 1, self.config.ece_bins + 1)
        bin_lowers = bin_boundaries[:-1]
        bin_uppers = bin_boundaries[1:]
        
        ece = 0.0
        mce = 0.0
        bin_accs = []
        bin_confs = []
        bin_counts = []
        
        for bin_lower, bin_upper in zip(bin_lowers, bin_uppers):
            in_bin = (confidences > bin_lower) & (confidences <= bin_upper)
            prop_in_bin = in_bin.mean()
            
            if prop_in_bin > 0:
                accuracy_in_bin = accuracies[in_bin].mean()
                avg_confidence_in_bin = confidences[in_bin].mean()
                ece += np.abs(avg_confidence_in_bin - accuracy_in_bin) * prop_in_bin
                mce = max(mce, np.abs(avg_confidence_in_bin - accuracy_in_bin))
                
                bin_accs.append(float(accuracy_in_bin))
                bin_confs.append(float(avg_confidence_in_bin))
                bin_counts.append(int(in_bin.sum()))
        
        nll = -np.log(probs[np.arange(len(labels)), labels] + 1e-10).mean()
        
        one_hot = np.zeros_like(probs)
        one_hot[np.arange(len(labels)), labels] = 1
        brier = np.mean(np.sum((probs - one_hot) ** 2, axis=1))
        
        reliability_diagram = {
            'bin_centers': ((bin_lowers + bin_uppers) / 2).tolist(),
            'accuracies': bin_accs,
            'confidences': bin_confs,
            'counts': bin_counts
        }
        
        return CalibrationMetrics(
            ece=float(ece),
            mce=float(mce),
            nll=float(nll),
            brier=float(brier),
            reliability_diagram=reliability_diagram
        )
    
    def should_reject_prediction(self, uncertainty: float) -> bool:
        if self.config.rejection_threshold is None or not self._fitted:
            return False
        return uncertainty > self.config.rejection_threshold
    
    @staticmethod
    def _softmax(x: np.ndarray) -> np.ndarray:
        exp_x = np.exp(x - np.max(x, axis=-1, keepdims=True))
        return exp_x / np.sum(exp_x, axis=-1, keepdims=True)
    
    def save(self, path: Path) -> None:
        if not self._fitted:
            raise RuntimeError("Cannot save unfitted calibration")
        
        state = {
            'config': self.config.model_dump(),
            'calibrator_params': self.calibrator.get_params() if self.calibrator else None,
            'calibration_stats': self.calibration_stats._asdict() if self.calibration_stats else None,
            'fitted': self._fitted
        }
        
        with open(path, 'w') as f:
            json.dump(state, f, indent=2)
        
        logger.info(f"Calibration saved to {path}")
    
    def load(self, path: Path) -> None:
        with open(path, 'r') as f:
            state = json.load(f)
        
        self.config = CalibrationConfig(**state['config'])
        self._fitted = state['fitted']
        
        if self._fitted and state['calibrator_params']:
            self.calibrator = self._create_calibrator()
            params = state['calibrator_params']
            if params['method'] == 'temperature_scaling' and isinstance(self.calibrator, TemperatureScaling):
                self.calibrator.temperature = nn.Parameter(
                    torch.tensor([params['temperature']], device=self.device)
                )
                self.calibrator.fitted = params['fitted']
            # Add loading for other methods as needed
        
        if state['calibration_stats']:
            stats = state['calibration_stats']
            self.calibration_stats = CalibrationMetrics(
                ece=stats['ece'],
                mce=stats['mce'],
                nll=stats['nll'],
                brier=stats['brier'],
                reliability_diagram=stats['reliability_diagram']
            )
        
        logger.info(f"Calibration loaded from {path}")
