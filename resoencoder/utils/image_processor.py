from PIL import Image, ImageFilter, ImageEnhance
import numpy as np
from typing import Dict, List, Any, Tuple
import cv2
import torch

class EducationalImageProcessor:
    """
    Specialized image processor for educational content
    Handles diagrams, equations, charts, and educational photos
    """
    
    def __init__(self):
        self.supported_formats = ['JPEG', 'PNG', 'BMP', 'TIFF']
        
        # Content type detection parameters
        self.diagram_threshold = 0.7
        self.equation_threshold = 0.6
        
    def preprocess_image(self, image_path: str, target_size: Tuple[int, int] = (224, 224)) -> Dict[str, Any]:
        """
        Preprocess educational image and extract features
        """
        try:
            # Load image
            if isinstance(image_path, str):
                image = Image.open(image_path).convert('RGB')
            else:
                image = image_path.convert('RGB')
            
            # Basic image info
            width, height = image.size
            aspect_ratio = width / height
            
            # Content analysis
            content_analysis = self.analyze_educational_content(image)
            
            # Enhanced preprocessing for educational content
            processed_image = self._enhance_educational_image(image, target_size)
            
            return {
                'original_dimensions': (width, height),
                'aspect_ratio': aspect_ratio,
                'content_analysis': content_analysis,
                'processed_image': processed_image,
                'is_educational': content_analysis['is_diagram'] or content_analysis['is_equation'],
                'processing_success': True
            }
            
        except Exception as e:
            return {
                'processing_success': False,
                'error': str(e),
                'is_educational': False
            }
    
    def analyze_educational_content(self, image: Image.Image) -> Dict[str, Any]:
        """
        Analyze image to detect educational content type
        """
        # Convert to numpy for OpenCV processing
        np_image = np.array(image)
        gray_image = cv2.cvtColor(np_image, cv2.COLOR_RGB2GRAY)
        
        # Calculate image statistics
        image_std = np.std(gray_image)
        image_mean = np.mean(gray_image)
        
        # Edge detection for diagram/equation detection
        edges = cv2.Canny(gray_image, 50, 150)
        edge_density = np.sum(edges > 0) / (edges.shape[0] * edges.shape[1])
        
        # Texture analysis
        texture_score = self._calculate_texture_score(gray_image)
        
        # Content type classification
        is_diagram = edge_density > 0.1 and image_std < 80
        is_equation = edge_density > 0.05 and texture_score < 0.3
        is_chart = self._detect_chart_patterns(np_image)
        is_photo = not (is_diagram or is_equation or is_chart)
        
        # Confidence scores
        diagram_confidence = min(edge_density * 5, 1.0) if is_diagram else 0.0
        equation_confidence = min(edge_density * 3, 1.0) if is_equation else 0.0
        
        return {
            'is_diagram': is_diagram,
            'is_equation': is_equation,
            'is_chart': is_chart,
            'is_photo': is_photo,
            'edge_density': edge_density,
            'texture_score': texture_score,
            'image_std': image_std,
            'image_mean': image_mean,
            'diagram_confidence': diagram_confidence,
            'equation_confidence': equation_confidence,
            'primary_content_type': self._get_primary_content_type(is_diagram, is_equation, is_chart, is_photo)
        }
    
    def _calculate_texture_score(self, gray_image: np.ndarray) -> float:
        """Calculate texture complexity score"""
        # Use variance of Laplacian as texture measure
        laplacian_var = cv2.Laplacian(gray_image, cv2.CV_64F).var()
        # Normalize to 0-1 range
        return min(laplacian_var / 1000, 1.0)
    
    def _detect_chart_patterns(self, image: np.ndarray) -> bool:
        """Detect chart patterns using color and shape analysis"""
        # Convert to HSV for color analysis
        hsv = cv2.cvtColor(image, cv2.COLOR_RGB2HSV)
        
        # Look for saturated colors (common in charts)
        saturation = hsv[:, :, 1]
        high_saturation_pixels = np.sum(saturation > 100) / saturation.size
        
        # Look for grid patterns (common in charts)
        edges = cv2.Canny(image, 50, 150)
        horizontal_lines = self._detect_horizontal_lines(edges)
        vertical_lines = self._detect_vertical_lines(edges)
        
        has_grid = horizontal_lines > 0.01 and vertical_lines > 0.01
        
        return high_saturation_pixels > 0.3 or has_grid
    
    def _detect_horizontal_lines(self, edges: np.ndarray) -> float:
        """Detect horizontal lines using Hough transform"""
        lines = cv2.HoughLinesP(edges, 1, np.pi/180, threshold=50, minLineLength=30, maxLineGap=10)
        if lines is None:
            return 0.0
        
        horizontal_count = 0
        for line in lines:
            x1, y1, x2, y2 = line[0]
            angle = np.abs(np.arctan2(y2 - y1, x2 - x1) * 180 / np.pi)
            if abs(angle) < 10 or abs(angle - 180) < 10:  # Horizontal lines
                horizontal_count += 1
        
        return horizontal_count / edges.size if edges.size > 0 else 0.0
    
    def _detect_vertical_lines(self, edges: np.ndarray) -> float:
        """Detect vertical lines using Hough transform"""
        lines = cv2.HoughLinesP(edges, 1, np.pi/180, threshold=50, minLineLength=30, maxLineGap=10)
        if lines is None:
            return 0.0
        
        vertical_count = 0
        for line in lines:
            x1, y1, x2, y2 = line[0]
            angle = np.abs(np.arctan2(y2 - y1, x2 - x1) * 180 / np.pi)
            if abs(angle - 90) < 10:  # Vertical lines
                vertical_count += 1
        
        return vertical_count / edges.size if edges.size > 0 else 0.0
    
    def _get_primary_content_type(self, is_diagram: bool, is_equation: bool, is_chart: bool, is_photo: bool) -> str:
        """Determine primary content type"""
        if is_diagram:
            return 'diagram'
        elif is_equation:
            return 'equation'
        elif is_chart:
            return 'chart'
        else:
            return 'photo'
    
    def _enhance_educational_image(self, image: Image.Image, target_size: Tuple[int, int]) -> Image.Image:
        """
        Enhance educational images for better processing
        """
        # Resize
        image = image.resize(target_size, Image.Resampling.LANCZOS)
        
        # Enhance contrast for educational content
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(1.2)
        
        # Sharpen for clearer diagrams/equations
        image = image.filter(ImageFilter.SHARPEN)
        
        return image
    
    def extract_text_regions(self, image: Image.Image) -> List[Dict[str, Any]]:
        """
        Extract text regions from educational images (for OCR integration)
        """
        # This would integrate with OCR systems
        # For now, return empty list as placeholder
        return []
    
    def detect_mathematical_symbols(self, image: Image.Image) -> List[Dict[str, Any]]:
        """
        Detect mathematical symbols and equations
        """
        # Placeholder for symbol detection
        # In production, this would use specialized ML models
        return []

# Factory function
def create_image_processor() -> EducationalImageProcessor:
    return EducationalImageProcessor()