import torch
import torch.nn as nn
from torchvision import models, transforms
from PIL import Image
import numpy as np
from typing import Dict, List, Any, Optional, Union
import warnings
import logging

logger = logging.getLogger(__name__)

class ImageEncoder(nn.Module):
    """
    Image encoder for educational content (diagrams, equations, charts, photos)
    
    Uses pre-trained ResNet backbone with custom projection to resonance space.
    Supports batch processing, content-type detection, and multimodal alignment.
    
    Args:
        model_name: Pretrained model name ('resnet50', 'resnet34', 'resnet18')
        projection_dim: Output dimension for resonance space projection
        device: Computing device ('cuda', 'cpu', or None for auto-detect)
        freeze_backbone: Whether to freeze ResNet weights during training
    """
    
    SUPPORTED_MODELS = {
        'resnet18': (models.resnet18, 512),
        'resnet34': (models.resnet34, 512),
        'resnet50': (models.resnet50, 2048),
        'resnet101': (models.resnet101, 2048),
    }
    
    def __init__(
        self,
        model_name: str = 'resnet50',
        projection_dim: int = 256,
        device: Optional[str] = None,
        freeze_backbone: bool = True
    ):
        super().__init__()
        
        if model_name not in self.SUPPORTED_MODELS:
            raise ValueError(
                f"Unsupported model: {model_name}. "
                f"Available: {list(self.SUPPORTED_MODELS.keys())}"
            )
        
        self.model_name = model_name
        self.projection_dim = projection_dim
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        self.freeze_backbone = freeze_backbone
        
        logger.info(f"📥 Loading image model: {model_name} on {self.device}")
        
        # Load pre-trained backbone
        model_fn, backbone_dim = self.SUPPORTED_MODELS[model_name]
        self.backbone = model_fn(pretrained=True)
        
        # Remove classification head
        self.backbone.fc = nn.Identity()
        self.feature_dim = backbone_dim
        
        # Freeze backbone if requested
        if freeze_backbone:
            for param in self.backbone.parameters():
                param.requires_grad = False
            self.backbone.eval()
        
        # Projection network to resonance space
        self.projection = nn.Sequential(
            nn.Linear(self.feature_dim, 512),
            nn.BatchNorm1d(512),
            nn.ReLU(inplace=True),
            nn.Dropout(0.1),
            nn.Linear(512, projection_dim),
            nn.LayerNorm(projection_dim)
        )
        
        # Image preprocessing pipeline
        self.transform = transforms.Compose([
            transforms.Resize((224, 224), interpolation=transforms.InterpolationMode.BILINEAR),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],  # ImageNet stats
                std=[0.229, 0.224, 0.225]
            )
        ])
        
        # Move to device
        self.to(self.device)
        
        logger.info(f"✅ Image encoder initialized: {model_name} -> {projection_dim}D")
    
    def forward(self, images: List[Union[Image.Image, str]]) -> torch.Tensor:
        """
        Encode batch of images to resonance space.
        
        Args:
            images: List of PIL Images or file paths
            
        Returns:
            Tensor of shape (batch_size, projection_dim)
        """
        if not images:
            raise ValueError("Image list cannot be empty")
        
        # Preprocess images
        processed_images = []
        for img in images:
            if isinstance(img, str):
                # Load from file path
                try:
                    img = Image.open(img).convert('RGB')
                except Exception as e:
                    logger.warning(f"Failed to load image {img}: {e}")
                    continue
            elif not isinstance(img, Image.Image):
                continue
                
            processed_img = self.transform(img)
            processed_images.append(processed_img)
        
        if not processed_images:
            raise ValueError("No valid images to encode")
        
        batch_tensor = torch.stack(processed_images).to(self.device)
        
        # Extract features (with gradient control)
        with torch.set_grad_enabled(not self.freeze_backbone):
            features = self.backbone(batch_tensor)
        
        # Project to resonance space
        projections = self.projection(features)
        return projections
    
    def encode_single(self, image: Union[Image.Image, str]) -> torch.Tensor:
        """Encode single image and return 1D tensor"""
        result = self.forward([image])
        return result.squeeze(0)
    
    def encode_with_metadata(
        self,
        image: Union[Image.Image, str],
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Encode image with rich metadata for educational content.
        
        Returns:
            Dictionary containing embedding, visual features, and metadata
        """
        # Load image if path
        if isinstance(image, str):
            pil_image = Image.open(image).convert('RGB')
        else:
            pil_image = image
        
        # Get embedding
        embedding = self.encode_single(pil_image)
        
        # Extract visual features
        visual_features = self.extract_visual_features(pil_image)
        
        return {
            'type': 'image',
            'embedding': embedding.detach().cpu().numpy(),
            'signature': embedding.detach().cpu().numpy(),  # For compatibility
            'visual_features': visual_features,
            'metadata': metadata or {},
            'device': str(self.device)
        }
    
    def extract_visual_features(self, image: Image.Image) -> Dict[str, Any]:
        """
        Extract detailed visual features for educational content analysis.
        
        Returns:
            Dictionary with dimensions, content type, and educational heuristics
        """
        width, height = image.size
        aspect_ratio = width / height if height > 0 else 0
        
        # Content type detection
        content_type = self._detect_content_type(image)
        
        # Color analysis
        np_rgb = np.array(image.convert('RGB'))
        color_stats = {
            'mean_brightness': float(np.mean(np_rgb)),
            'std_brightness': float(np.std(np_rgb)),
            'dominant_colors': self._extract_dominant_colors(image)
        }
        
        # Educational content heuristics
        visual_features = {
            'dimensions': (width, height),
            'aspect_ratio': float(aspect_ratio),
            'content_type': content_type,
            'is_diagram': content_type in ['diagram', 'flowchart', 'graph'],
            'is_equation': content_type == 'equation',
            'is_chart': content_type in ['chart', 'plot', 'graph'],
            'is_photo': content_type == 'photo',
            'is_screenshot': content_type == 'screenshot',
            'color_stats': color_stats,
            'complexity_score': self._estimate_complexity(image)
        }
        
        return visual_features
    
    def _detect_content_type(self, image: Image.Image) -> str:
        """
        Heuristic content type detection for educational images.
        
        Categories: diagram, equation, chart, photo, screenshot, text
        """
        # Convert for analysis
        gray = image.convert('L')
        np_gray = np.array(gray)
        np_rgb = np.array(image.convert('RGB'))
        
        # Image statistics
        std_dev = float(np.std(np_gray))
        mean_val = float(np.mean(np_gray))
        width, height = image.size
        
        # Edge density (simple approximation)
        edges = self._simple_edge_detection(np_gray)
        edge_density = np.mean(edges)
        
        # Text density heuristic (high contrast regions)
        text_regions = np.abs(np_gray.astype(float) - mean_val) > 100
        text_density = np.mean(text_regions)
        
        # Classification heuristics
        if std_dev < 15 and edge_density > 0.1:
            # Low variance, high edges = likely diagram/flowchart
            return 'diagram'
        elif std_dev < 30 and text_density > 0.3:
            # Medium variance, high text = equation or formula
            return 'equation'
        elif edge_density > 0.3 and std_dev > 40:
            # High edges, high variance = chart/plot
            return 'chart'
        elif mean_val < 50 or mean_val > 220:
            # Very dark or very bright = likely screenshot
            return 'screenshot'
        elif text_density > 0.5 and std_dev < 60:
            # High text content = text-heavy image
            return 'text'
        else:
            # Default to photo
            return 'photo'
    
    def _simple_edge_detection(self, image_array: np.ndarray) -> np.ndarray:
        """Simple Sobel-like edge detection for heuristics"""
        # Horizontal gradient
        h_grad = np.abs(np.roll(image_array, -1, axis=1) - np.roll(image_array, 1, axis=1))
        # Vertical gradient
        v_grad = np.abs(np.roll(image_array, -1, axis=0) - np.roll(image_array, 1, axis=0))
        # Combined
        edges = (h_grad + v_grad) / 2
        return edges > 30  # Threshold
    
    def _extract_dominant_colors(self, image: Image.Image, k: int = 3) -> List[List[float]]:
        """Extract k dominant colors using simple quantization"""
        np_img = np.array(image.convert('RGB')).reshape(-1, 3)
        
        # Simple k-means approximation using numpy
        # Sample points for efficiency
        if len(np_img) > 10000:
            indices = np.random.choice(len(np_img), 10000, replace=False)
            np_img = np_img[indices]
        
        # Initialize centroids randomly
        centroids = np_img[np.random.choice(len(np_img), k, replace=False)]
        
        # Simple k-means iterations
        for _ in range(10):
            # Assign points to nearest centroid
            distances = np.sqrt(((np_img[:, None] - centroids[None, :]) ** 2).sum(axis=2))
            labels = np.argmin(distances, axis=1)
            
            # Update centroids
            new_centroids = np.array([
                np_img[labels == i].mean(axis=0) if np.any(labels == i) else centroids[i]
                for i in range(k)
            ])
            
            if np.allclose(centroids, new_centroids):
                break
            centroids = new_centroids
        
        return centroids.astype(float).tolist()
    
    def _estimate_complexity(self, image: Image.Image) -> float:
        """Estimate visual complexity score (0-1) for educational content"""
        gray = np.array(image.convert('L'))
        
        # Multiple complexity indicators
        std_complexity = min(np.std(gray) / 100, 1.0)
        
        # Edge complexity
        edges = self._simple_edge_detection(gray)
        edge_complexity = float(np.mean(edges))
        
        # Color complexity (if RGB)
        if image.mode == 'RGB':
            rgb = np.array(image)
            color_var = np.mean([np.var(rgb[:,:,i]) for i in range(3)])
            color_complexity = min(color_var / 1000, 1.0)
        else:
            color_complexity = 0.0
        
        # Weighted combination
        complexity = 0.4 * std_complexity + 0.4 * edge_complexity + 0.2 * color_complexity
        return float(min(max(complexity, 0.0), 1.0))
    
    def get_feature_dim(self) -> int:
        """Get output feature dimension"""
        return self.projection_dim
    
    def set_training_mode(self, training: bool = True):
        """Toggle training mode (unfreezes backbone if needed)"""
        if training and self.freeze_backbone:
            logger.warning("Backbone is frozen; set freeze_backbone=False to enable training")
        
        self.train(training)
        if not self.freeze_backbone:
            self.backbone.train(training)
        else:
            self.backbone.eval()
    
    def to_resonance_signature(self, image: Union[Image.Image, str]) -> Dict[str, Any]:
        """
        Create a resonance-compatible signature from an image.
        
        This method aligns with the ResonanceEncoder signature format
        for multimodal fusion in the Resonance Engine.
        """
        embedding = self.encode_single(image)
        visual_features = self.extract_visual_features(
            Image.open(image).convert('RGB') if isinstance(image, str) else image
        )
        
        return {
            'type': 'image',
            'embedding': embedding.detach().cpu().numpy(),
            'signature': embedding.detach().cpu().numpy(),  # Alias for compatibility
            'projected_embedding': embedding.detach().cpu().numpy(),
            'frequency_profile': self._generate_frequency_profile(embedding),
            'visual_features': visual_features,
            'content_type': visual_features.get('content_type', 'unknown'),
            'metadata': {
                'model': self.model_name,
                'feature_dim': self.projection_dim,
                'device': str(self.device)
            }
        }
    
    def _generate_frequency_profile(self, embedding: torch.Tensor, num_bands: int = 64) -> np.ndarray:
        """Generate frequency-style profile from embedding for resonance analysis"""
        embedding_np = embedding.detach().cpu().numpy()
        
        # Split embedding into bands and compute energy
        bands = np.array_split(np.abs(embedding_np), num_bands)
        energies = np.array([np.mean(band) for band in bands], dtype=np.float32)
        
        # Normalize
        max_val = np.max(energies)
        if max_val > 1e-8:
            energies = energies / max_val
        
        return energies


# Factory function for easy creation
def create_image_encoder(
    model_name: str = 'resnet50',
    projection_dim: int = 256,
    device: Optional[str] = None,
    freeze_backbone: bool = True
) -> ImageEncoder:
    """
    Create and configure an ImageEncoder instance.
    
    Args:
        model_name: Pretrained ResNet variant
        projection_dim: Output dimension for resonance alignment
        device: Target device ('cuda', 'cpu', or None for auto)
        freeze_backbone: Whether to freeze pretrained weights
        
    Returns:
        Configured ImageEncoder instance
    """
    return ImageEncoder(
        model_name=model_name,
        projection_dim=projection_dim,
        device=device,
        freeze_backbone=freeze_backbone
    )


# Utility: Batch encoding helper
def encode_image_batch(
    encoder: ImageEncoder,
    image_paths: List[str],
    batch_size: int = 8,
    show_progress: bool = False
) -> List[Dict[str, Any]]:
    """
    Encode multiple images with progress tracking and error handling.
    
    Args:
        encoder: Pre-configured ImageEncoder instance
        image_paths: List of image file paths
        batch_size: Number of images per forward pass
        show_progress: Print progress information
        
    Returns:
        List of resonance signatures for each successfully encoded image
    """
    results = []
    
    for i in range(0, len(image_paths), batch_size):
        batch = image_paths[i:i + batch_size]
        
        if show_progress:
            logger.info(f"Processing batch {i//batch_size + 1}/{(len(image_paths) + batch_size - 1)//batch_size}")
        
        try:
            # Encode batch
            embeddings = encoder(batch)
            
            # Create signatures
            for idx, (path, emb) in enumerate(zip(batch, embeddings)):
                try:
                    img = Image.open(path).convert('RGB')
                    sig = encoder.to_resonance_signature(img)
                    sig['metadata']['source_path'] = path
                    results.append(sig)
                except Exception as e:
                    logger.warning(f"Failed to process {path}: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"Batch encoding failed: {e}")
            # Fallback to single-image encoding
            for path in batch:
                try:
                    img = Image.open(path).convert('RGB')
                    sig = encoder.to_resonance_signature(img)
                    sig['metadata']['source_path'] = path
                    results.append(sig)
                except Exception as e2:
                    logger.warning(f"Failed to encode {path}: {e2}")
    
    if show_progress:
        logger.info(f"✅ Encoded {len(results)}/{len(image_paths)} images successfully")
    
    return results