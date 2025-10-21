import torch
import torch.nn as nn
from torchvision import models, transforms
from PIL import Image
import numpy as np
from typing import Dict, List, Any, Optional
import warnings

class ImageEncoder(nn.Module):
    """
    Image encoder for educational content (diagrams, equations, charts)
    Uses pre-trained ResNet with custom projection
    """
    
    def __init__(self, model_name: str = 'resnet50', projection_dim: int = 256):
        super().__init__()
        self.model_name = model_name
        self.projection_dim = projection_dim
        
        print(f"📥 Loading image model: {model_name}")
        
        # Load pre-trained model
        if model_name == 'resnet50':
            self.backbone = models.resnet50(pretrained=True)
            # Remove classification head
            self.feature_dim = self.backbone.fc.in_features
            self.backbone.fc = nn.Identity()
        elif model_name == 'resnet34':
            self.backbone = models.resnet34(pretrained=True)
            self.feature_dim = self.backbone.fc.in_features
            self.backbone.fc = nn.Identity()
        else:
            raise ValueError(f"Unsupported model: {model_name}")
        
        # Projection to resonance space
        self.projection = nn.Sequential(
            nn.Linear(self.feature_dim, 512),
            nn.BatchNorm1d(512),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(512, projection_dim),
            nn.LayerNorm(projection_dim)
        )
        
        # Image transformations
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])
        
        print(f"✅ Image encoder initialized: {model_name} -> {projection_dim}D")
    
    def forward(self, images: List[Image.Image]) -> torch.Tensor:
        """Encode batch of images"""
        # Preprocess images
        processed_images = []
        for img in images:
            if isinstance(img, str):
                # Load from path
                img = Image.open(img).convert('RGB')
            processed_img = self.transform(img)
            processed_images.append(processed_img)
        
        batch_tensor = torch.stack(processed_images)
        
        # Extract features
        with torch.no_grad():
            features = self.backbone(batch_tensor)
        
        # Project to resonance space
        projections = self.projection(features)
        return projections
    
    def encode_single(self, image: Image.Image) -> torch.Tensor:
        """Encode single image"""
        return self.forward([image]).squeeze(0)
    
    def extract_visual_features(self, image: Image.Image) -> Dict[str, Any]:
        """Extract detailed visual features for educational content"""
        if isinstance(image, str):
            image = Image.open(image).convert('RGB')
        
        # Basic image analysis
        width, height = image.size
        aspect_ratio = width / height
        mode = image.mode
        
        # Simple content type detection (heuristic)
        content_type = self._detect_content_type(image)
        
        return {
            'dimensions': (width, height),
            'aspect_ratio': aspect_ratio,
            'color_mode': mode,
            'content_type': content_type,
            'is_diagram': content_type in ['diagram', 'chart', 'equation'],
            'is_photo': content_type == 'photo'
        }
    
    def _detect_content_type(self, image: Image.Image) -> str:
        """Heuristic content type detection"""
        # Convert to grayscale for analysis
        gray = image.convert('L')
        np_image = np.array(gray)
        
        # Calculate image statistics
        std_dev = np.std(np_image)
        mean_val = np.mean(np_image)
        
        # Simple heuristics
        if std_dev < 20:  # Very low variance - likely diagram
            return 'diagram'
        elif std_dev < 50:  # Medium variance - could be equation
            return 'equation'
        elif mean_val < 100 or mean_val > 200:  # Extreme brightness - chart
            return 'chart'
        else:
            return 'photo'
    
    def get_feature_dim(self) -> int:
        """Get feature dimension"""
        return self.projection_dim

# Factory function
def create_image_encoder(model_name: str = 'resnet50', projection_dim: int = 256) -> ImageEncoder:
    """Create image encoder with configuration"""
    return ImageEncoder(model_name, projection_dim)