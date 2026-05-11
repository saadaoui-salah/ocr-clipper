"""
Full-Screen OCR-Based Call of Duty Kill Detection System

This module implements an intelligent OCR scanning system that detects kill events
across the entire video frame by analyzing screen text. It combines adaptive region
prioritization, intelligent preprocessing, and temporal deduplication to achieve
high accuracy kill detection without relying on fixed UI regions.

Architecture:
1. Full-frame OCR scanning with adaptive region prioritization
2. Intelligent preprocessing (contrast, thresholding, noise reduction)
3. Call of Duty-specific text pattern detection
4. Temporal grouping to avoid duplicate detections
5. Performance optimization through motion detection and frame skipping
"""

import logging
from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Optional
from collections import defaultdict
from datetime import datetime, timedelta
import numpy as np 
import cv2
import av
from enum import Enum
import os
import shutil
from pathlib import Path
import subprocess
from config import FFMPEG_PATH
from config_ocr import *
from colorful_logs import (
    Colors, log_success, log_error, log_warning, log_info, 
    log_progress, log_section, log_frame_info, log_detection,
    log_kill_event, log_batch_info
)
from editing.vertical_video_converter import VerticalVideoConverter
from upload_apis.buffer_uploader import BufferUploader

logger = logging.getLogger(__name__)

# Legacy color codes for backward compatibility
COLOR_RESET = Colors.RESET
COLOR_GREEN = Colors.GREEN
COLOR_YELLOW = Colors.YELLOW
COLOR_CYAN = Colors.CYAN
COLOR_MAGENTA = Colors.MAGENTA
COLOR_RED = Colors.RED
COLOR_ORANGE = Colors.ORANGE 


class UIZone(Enum):
    """Priority UI zones for OCR scanning in Call of Duty."""
    TOP_RIGHT = "top_right"      # Primary killfeed location
    CENTER = "center"             # Kill banners
    TOP_CENTER = "top_center"     # Banners
    MID_LEFT = "mid_left"         # Left-side overlays
    FULLSCREEN = "fullscreen"     # Last resort full scan


@dataclass
class OCRDetection:
    """Single OCR text detection result."""
    text: str
    confidence: float
    bbox: Tuple[int, int, int, int]  # (x, y, w, h)
    zone: UIZone
    timestamp: float


@dataclass
class KillEvent:
    """Detected kill event with metadata."""
    timestamp: float
    detected_text: str
    kill_type: str  # "killed", "eliminated", "downed", "finished"
    detected_regions: List[Tuple[int, int, int, int]] = field(default_factory=list)
    confidence: float = 0.0
    player_name: Optional[str] = None
    weapon_info: Optional[str] = None
    raw_ocr_data: List[OCRDetection] = field(default_factory=list)


class ValidationNode:
    def __init__(self, next_node: Optional['ValidationNode'] = None, description: str = "", min_confidence: float = 0.0, zone: UIZone=None, keywords: List[str] = None, score_weight: float = 0):
        # define all proporties
        self.next_node = next_node
        self.description = description
        self.min_confidence = min_confidence
        self.zone = zone
        self.keywords = keywords or []
        self.score_weight = score_weight


class DebugVisualizer:
    """Visualizes OCR detections and kill regions for debugging."""
    
    def __init__(self, debug_dir: Optional[str] = None, display_live: bool = False):
        """
        Initialize debug visualizer.
        
        Args:
            debug_dir: Directory to save debug frames (None = no saving)
            display_live: Whether to display frames in real-time using cv2.imshow()
        """
        self.debug_dir = Path(debug_dir) if debug_dir else None
        self.display_live = display_live
        
        if self.debug_dir:
            self.debug_dir.mkdir(parents=True, exist_ok=True)
            self.frame_count = 0
    
    def draw_frame_analysis(self, frame: np.ndarray, 
                           zone_regions: Dict[UIZone, Tuple[int, int, int, int]],
                           detections: List[OCRDetection],
                           timestamp: float,
                           kill_events: Optional[List[KillEvent]] = None) -> np.ndarray:
        """
        Draw analysis overlay on frame showing zones and detections.
        
        Args:
            frame: Original video frame (BGR)
            zone_regions: Mapping of UIZones to their regions
            detections: List of OCR detections found
            timestamp: Current timestamp
            kill_events: List of detected kill events (optional)
        
        Returns:
            Frame with debug overlays
        """
        debug_frame = frame.copy()
        
        # Draw zone rectangles with priority-based colors
        zone_colors = {
            UIZone.TOP_RIGHT: (0, 255, 0),      # Green - highest priority
            UIZone.CENTER: (0, 165, 255),       # Orange
            UIZone.MID_LEFT: (255, 0, 255),     # Magenta
            UIZone.FULLSCREEN: (128, 128, 128), # Gray
        }
        
        for zone, region in zone_regions.items():
            x, y, w, h = region
            color = zone_colors.get(zone, (200, 200, 200))
            
            # Draw zone rectangle
            cv2.rectangle(debug_frame, (x, y), (x + w, y + h), color, 2)
            
            # Add zone label
            label = f"{zone.value}"
            cv2.putText(debug_frame, label, (x + 5, y + 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
        
        # Draw detection boxes and text
        for detection in detections:
            x, y, w, h = detection.bbox
            
            # Color based on confidence
            if detection.confidence > 0.8:
                box_color = (0, 255, 0)  # Green - high confidence
            elif detection.confidence > 0.6:
                box_color = (0, 165, 255)  # Orange - medium
            else:
                box_color = (0, 0, 255)  # Red - low confidence
            
            # Draw detection box
            cv2.rectangle(debug_frame, (x, y), (x + w, y + h), box_color, 2)
            
            # Add detection text
            text_label = f"{detection.text[:30]}"  # Truncate long text
            conf_str = f"({detection.confidence:.2f})"
            
            # Background for text readability
            text_size = cv2.getTextSize(text_label, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)[0]
            cv2.rectangle(debug_frame, (x, y - 25), (x + text_size[0] + 5, y),
                         box_color, -1)
            
            cv2.putText(debug_frame, text_label, (x + 2, y - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
            cv2.putText(debug_frame, conf_str, (x + 2, y - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.3, (255, 255, 255), 1)
        
        # Draw detected kill events
        if kill_events:
            for event in kill_events:
                for region in event.detected_regions:
                    x, y, w, h = region
                    # Draw with thicker line for kills
                    cv2.rectangle(debug_frame, (x, y), (x + w, y + h), (0, 255, 255), 3)
                    
                    # Add kill info
                    kill_label = f"KILL: {event.kill_type}"
                    text_size = cv2.getTextSize(kill_label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)[0]
                    cv2.rectangle(debug_frame, (x, y - 30), (x + text_size[0] + 5, y),
                                 (0, 255, 255), -1)
                    cv2.putText(debug_frame, kill_label, (x + 2, y - 12),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 2)
        
        # Add timestamp and frame info
        info_text = f"Time: {self.format_mmss(timestamp)}s | Detections: {len(detections)} | Kills: {len(kill_events) if kill_events else 0}"
        cv2.putText(debug_frame, info_text, (10, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Display legend
        legend_y = 60
        legends = [
            ("Green zones", (0, 255, 0)),
            ("High conf", (0, 255, 0)),
            ("Medium conf", (0, 165, 255)),
            ("Low conf", (0, 0, 255)),
            ("Kill detected", (0, 255, 255)),
        ]
        
        for i, (text, color) in enumerate(legends):
            cv2.circle(debug_frame, (10 + i * 150, legend_y), 5, color, -1)
            cv2.putText(debug_frame, text, (20 + i * 150, legend_y + 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)
        
        return debug_frame
    
    def draw_ocr_variants(self, frame: np.ndarray, variants: Dict[str, np.ndarray],
                         timestamp: float) -> np.ndarray:
        """
        Create a grid showing different OCR preprocessing variants.
        
        Args:
            frame: Original frame
            variants: Dict of {name: preprocessed_frame}
            timestamp: Current timestamp
        
        Returns:
            Grid image showing all variants
        """
        variant_list = list(variants.items())
        grid_cols = 3
        grid_rows = (len(variant_list) + grid_cols - 1) // grid_cols
        
        # Resize variants for grid
        h, w = frame.shape[:2]
        tile_w, tile_h = max(200, w // 3), max(150, h // 3)
        
        grid = np.zeros((tile_h * grid_rows + 40, tile_w * grid_cols, 3), dtype=np.uint8)
        
        for idx, (name, variant) in enumerate(variant_list):
            row = idx // grid_cols
            col = idx % grid_cols
            
            # Convert grayscale to BGR if needed
            if len(variant.shape) == 2:
                variant_bgr = cv2.cvtColor(variant, cv2.COLOR_GRAY2BGR)
            else:
                variant_bgr = variant
            
            # Resize to tile size
            resized = cv2.resize(variant_bgr, (tile_w, tile_h))
            
            # Place in grid
            y_start = row * tile_h + 40
            x_start = col * tile_w
            grid[y_start:y_start + tile_h, x_start:x_start + tile_w] = resized
            
            # Add label
            cv2.putText(grid, name, (x_start + 5, 25),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Add timestamp
        cv2.putText(grid, f"OCR Variants - Time: {self.format_mmss(timestamp)}s", (10, 25),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        
        return grid
    
    def save_debug_frame(self, frame: np.ndarray, label: str = ""):
        """
        Save debug frame to disk.
        
        Args:
            frame: Frame to save
            label: Optional label/description
        """
        if not self.debug_dir:
            return
        
        self.frame_count += 1
        filename = f"debug_{self.frame_count:06d}"
        if label:
            filename += f"_{label}"
        filename += ".png"
        
        filepath = self.debug_dir / filename
        cv2.imwrite(str(filepath), frame)
        logger.debug(f"Saved debug frame: {filepath}")
    
    def display_frame(self, frame: np.ndarray, window_name: str = "Debug View"):
        """
        Display frame using cv2.imshow().
        
        Args:
            frame: Frame to display
            window_name: Name of the window
        """
        if self.display_live:
            cv2.imshow(window_name, frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                cv2.destroyAllWindows()
                return False
        return True
    
    def print_detection_summary(self, detections: List[OCRDetection], 
                               kill_events: Optional[List[KillEvent]] = None):
        """
        Print a summary of detections to console.
        
        Args:
            detections: List of OCR detections
            kill_events: List of kill events (optional)
        """
        logger.info(f"\n{'='*70}")
        logger.info(f"Detection Summary:")
        logger.info(f"{'='*70}")
        
        if kill_events:
            logger.info(f"Kill Events Found: {len(kill_events)}")
            for i, event in enumerate(kill_events):
                logger.info(f"  [{i+1}] {event.kill_type.upper()}")
                logger.info(f"      Text: {event.detected_text}")
                logger.info(f"      Confidence: {event.confidence:.2f}")
                if event.player_name:
                    logger.info(f"      Player: {event.player_name}")
                if event.weapon_info:
                    logger.info(f"      Weapon: {event.weapon_info}")
        else:
            logger.info("No kill events detected in this frame")
        
        logger.info(f"\nOCR Detections: {len(detections)}")
        
        # Group by zone
        by_zone = defaultdict(list)
        for det in detections:
            by_zone[det.zone].append(det)
        
        for zone, det_list in sorted(by_zone.items(), key=lambda x: x[0].value):
            logger.info(f"  {zone.value}: {len(det_list)} detections")
            for det in det_list[:3]:  # Show first 3
                logger.info(f"    - '{det.text[:40]}' (conf: {det.confidence:.2f})")
            if len(det_list) > 3:
                logger.info(f"    ... and {len(det_list) - 3} more")
        
        logger.info(f"{'='*70}\n")


class FramePreprocessor:
    """Handles intelligent preprocessing of video frames for OCR."""
    
    def __init__(self, enable_adaptive_contrast=True):
        """
        Initialize preprocessor.
        
        Args:
            enable_adaptive_contrast: Use CLAHE for adaptive contrast enhancement
        """
        self.enable_adaptive_contrast = enable_adaptive_contrast
        self.clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    
    def preprocess_frame(self, frame: np.ndarray, target_regions: List[Tuple[int, int, int, int]] = None) -> Dict[str, np.ndarray]:
        """
        Preprocess a frame for OCR across multiple regions.
        
        Args:
            frame: Input video frame (BGR)
            target_regions: List of (x, y, w, h) regions to enhance
        
        Returns:
            Dictionary with preprocessed frame variants
        """
        if frame is None or frame.size == 0:
            return {}
        
        try:
            # Convert to grayscale
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # Apply adaptive contrast enhancement
            if self.enable_adaptive_contrast:
                enhanced = self.clahe.apply(gray)
            else:
                enhanced = gray
            
            # Create preprocessing variants based on performance configuration
            results = {
                'original_gray': gray,
            }

            if 'enhanced' in PERF_OCR_VARIANTS:
                results['enhanced'] = enhanced

            if 'contrast_stretched' in PERF_OCR_VARIANTS:
                results['contrast_stretched'] = self._contrast_stretch(enhanced)

            if 'adaptive_binary' in PERF_OCR_VARIANTS:
                results['adaptive_binary'] = cv2.adaptiveThreshold(
                    enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                    cv2.THRESH_BINARY, 11, 2
                )

            if 'inverse_binary' in PERF_OCR_VARIANTS:
                if 'adaptive_binary' not in results:
                    results['adaptive_binary'] = cv2.adaptiveThreshold(
                        enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                        cv2.THRESH_BINARY, 11, 2
                    )
                results['inverse_binary'] = cv2.bitwise_not(results['adaptive_binary'])

            if 'denoised' in PERF_OCR_VARIANTS:
                results['denoised'] = self._denoise_sharpen(enhanced)

            if 'morphed' in PERF_OCR_VARIANTS:
                if 'adaptive_binary' not in results:
                    results['adaptive_binary'] = cv2.adaptiveThreshold(
                        enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                        cv2.THRESH_BINARY, 11, 2
                    )
                results['morphed'] = self._morphological_clean(results['adaptive_binary'])

            return results
        
        except Exception as e:
            logger.error(f"Error preprocessing frame: {e}")
            return {}
    
    def _contrast_stretch(self, image: np.ndarray) -> np.ndarray:
        """Apply contrast stretching to normalize intensity levels."""
        p2, p98 = np.percentile(image, (2, 98))
        if p98 - p2 > 0:
            stretched = np.clip((image - p2) / (p98 - p2) * 255, 0, 255).astype(np.uint8)
            return stretched
        return image
    
    def _denoise_sharpen(self, image: np.ndarray) -> np.ndarray:
        """Apply light noise reduction followed by sharpening."""
        # Light bilateral filtering (preserves edges)
        denoised = cv2.bilateralFilter(image, 5, 75, 75)
        
        # Unsharp mask (sharpening)
        gaussian = cv2.GaussianBlur(denoised, (3, 3), 0)
        sharpened = cv2.addWeighted(denoised, 1.5, gaussian, -0.5, 0)
        
        return np.clip(sharpened, 0, 255).astype(np.uint8)
    
    def _morphological_clean(self, binary_image: np.ndarray) -> np.ndarray:
        """Remove small noise using morphological operations."""
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        
        # Remove small white noise
        cleaned = cv2.morphologyEx(binary_image, cv2.MORPH_OPEN, kernel, iterations=1)
        
        # Fill small holes
        cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, kernel, iterations=1)
        
        return cleaned
    
    def extract_region_variants(self, frame: np.ndarray, 
                                region: Tuple[int, int, int, int]) -> Dict[str, np.ndarray]:
        """Extract and preprocess a specific region."""
        x, y, w, h = region
        h_max, w_max = frame.shape[:2]
        
        x = max(0, x)
        y = max(0, y)
        w = min(w, w_max - x)
        h = min(h, h_max - y)
        
        if w <= 0 or h <= 0:
            return {}
        
        # Extract region
        roi = frame[y:y+h, x:x+w]
        
        # Resize if text is too small (< 20px height)
        if h < 20:
            scale = max(2, 30 // h)
            roi = cv2.resize(roi, (roi.shape[1] * scale, roi.shape[0] * scale), 
                            interpolation=cv2.INTER_CUBIC)
        
        # Preprocess extracted region
        return self.preprocess_frame(roi)


class AdaptiveRegionScanner:
    """Intelligently scans frame regions based on priority and motion."""
    
    def __init__(self, frame_width: int, frame_height: int):
        """
        Initialize adaptive scanner.
        
        Args:
            frame_width: Video frame width
            frame_height: Video frame height
        """
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.define_priority_zones()
    
    def define_priority_zones(self):
        """Define high-priority UI zones for Call of Duty."""
        from config_ocr import DETECTION_ZONES
        
        w, h = self.frame_width, self.frame_height
        
        self.zones = {}
        
        for zone_key, zone_config in DETECTION_ZONES.items():
            zone_enum = UIZone(zone_key)
            self.zones[zone_enum] = {
                'region': (
                    int(w * zone_config['left']),
                    int(h * zone_config['top']),
                    int(w * zone_config['width']),
                    int(h * zone_config['height'])
                ),
                'priority': zone_config['priority'],
                'description': zone_config['description']
            }
    
    def get_priority_zones(self, motion_detected: Dict[str, bool] = None) -> List[Tuple[UIZone, Tuple[int, int, int, int]]]:
        """
        Get zones to scan, ordered by priority.
        
        Args:
            motion_detected: Dict mapping UIZone to whether motion was detected
        
        Returns:
            List of (UIZone, region) tuples sorted by scan priority
        """
        if motion_detected is None:
            motion_detected = {}
        
        zones_to_scan = []
        
        for zone_type, zone_info in self.zones.items():
            priority = zone_info['priority']
            
            # Boost priority if motion detected in zone
            if motion_detected.get(zone_type, False):
                priority *= 1.5
            
            zones_to_scan.append((zone_type, zone_info['region'], priority))
        
        # Sort by priority (descending)
        zones_to_scan.sort(key=lambda x: x[2], reverse=True)
        
        # Limit zones scanned per frame for speed
        zones_to_scan = zones_to_scan[:PERF_MAX_SCAN_ZONES]
        return [(zone, region) for zone, region, _ in zones_to_scan]
    
    def get_sliding_window_regions(self, zone_region: Tuple[int, int, int, int],
                                   window_size: Tuple[int, int] = (200, 50),
                                   overlap: float = 0.5) -> List[Tuple[int, int, int, int]]:
        """
        Generate sliding window regions within a zone.
        
        Args:
            zone_region: (x, y, w, h) of the zone
            window_size: (width, height) of sliding window
            overlap: Overlap ratio (0.0-1.0)
        
        Returns:
            List of window regions
        """
        x, y, w, h = zone_region
        win_w, win_h = window_size
        
        stride_x = max(1, int(win_w * (1 - overlap)))
        stride_y = max(1, int(win_h * (1 - overlap)))
        
        windows = []
        for yy in range(y, y + h - win_h, stride_y):
            for xx in range(x, x + w - win_w, stride_x):
                windows.append((xx, yy, win_w, win_h))
        
        # Add final window at boundaries
        if x + w - win_w not in [r[0] for r in windows]:
            windows.append((max(x, x + w - win_w), y, win_w, win_h))
        
        return windows
    
    def detect_motion(self, frame: np.ndarray, prev_frame: Optional[np.ndarray]) -> Dict[UIZone, bool]:
        """
        Detect motion in priority zones.
        
        Args:
            frame: Current frame (BGR)
            prev_frame: Previous frame (BGR)
        
        Returns:
            Dict mapping UIZone to whether motion was detected
        """
        if prev_frame is None or prev_frame.shape != frame.shape:
            return {zone: False for zone in self.zones.keys()}
        
        try:
            gray_curr = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray_prev = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
            
            # Frame difference
            frame_diff = cv2.absdiff(gray_curr, gray_prev)
            
            # Threshold to binary
            _, diff_binary = cv2.threshold(frame_diff, 30, 255, cv2.THRESH_BINARY)
            
            motion_map = {}
            for zone_type, zone_info in self.zones.items():
                x, y, w, h = zone_info['region']
                region_diff = diff_binary[y:y+h, x:x+w]
                
                # Calculate motion percentage
                motion_percent = np.sum(region_diff > 0) / (w * h + 1e-6)
                motion_map[zone_type] = motion_percent > 0.02  # 2% threshold
            
            return motion_map
        
        except Exception as e:
            logger.warning(f"Error detecting motion: {e}")
            return {zone: False for zone in self.zones.keys()}


class OCRKillParser:
    """Parses OCR text to detect Call of Duty kill events."""
    
    # Kill patterns: (keyword, kill_type, priority)
    KILL_PATTERNS = [
        ('killed', 'killed', 1.0),
        ('eliminated', 'eliminated', 0.95),
        ('finishing', 'finished', 0.9),
        ('downed', 'downed', 0.85),
        ('finished', 'finished', 0.9),
        ('executed', 'finished', 0.88),
        ('elimination', 'eliminated', 0.85),
        ('execution', 'finished', 0.85),
    ]
    
    # Noise patterns to filter out
    NOISE_PATTERNS = [
        'chat', 'message', 'team', 'all', 'whisper',
        'score', 'points', 'streak', 'killstreak',
        'loading', 'connecting', 'match', 'game',
        'press', 'hold', 'continue', 'waiting',
    ]
    
    # Player name patterns (loose matching)
    PLAYER_NAME_SEPARATORS = ['->', '→', 'vs', '|']
    
    @classmethod
    def parse_detection(cls, ocr_text: str, confidence: float, bbox: Tuple[int, int, int, int]) -> Optional[Tuple[str, str, float]]:
        """
        Parse OCR text to detect kill events.
        
        Args:
            ocr_text: Raw OCR text
            confidence: OCR confidence score
            bbox: Bounding box (x, y, w, h)
        
        Returns:
            (kill_type, extracted_text, final_confidence) or None if not a kill
        """
        # Clean text
        text_lower = ocr_text.lower().strip()
        
        # Filter noise
        if any(noise in text_lower for noise in cls.NOISE_PATTERNS):
            return None
        
        # Check kill patterns
        best_match = None
        best_priority = 0
        
        for pattern, kill_type, priority in cls.KILL_PATTERNS:
            if pattern in text_lower and priority > best_priority:
                best_match = (kill_type, ocr_text, confidence * priority)
                best_priority = priority
        
        return best_match
    
    @classmethod
    def extract_player_names(cls, text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Extract player names from killfeed text.
        
        Args:
            text: Raw OCR text
        
        Returns:
            (player1_name, player2_name) or (None, None)
        """
        # Try to find player separator patterns
        for separator in cls.PLAYER_NAME_SEPARATORS:
            if separator in text:
                parts = text.split(separator)
                if len(parts) == 2:
                    player1 = parts[0].strip()
                    player2 = parts[1].strip()
                    
                    # Filter out junk
                    if len(player1) > 2 and len(player2) > 2:
                        return (player1, player2)
        
        return (None, None)


class MotionDiffFilter:
    """Intelligent frame filtering using motion and difference."""
    
    def __init__(self, threshold: float = 0.02):
        """
        Initialize motion filter.
        
        Args:
            threshold: Motion percentage threshold for keeping frame
        """
        self.threshold = threshold
        self.prev_frame = None
    
    def should_process_frame(self, frame: np.ndarray) -> bool:
        """
        Determine if frame should be processed based on motion.
        
        Args:
            frame: Current frame
        
        Returns:
            True if frame should be processed
        """
        if self.prev_frame is None:
            self.prev_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            return True
        
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # Check if frame sizes match
            if gray.shape != self.prev_frame.shape:
                logger.warning(f"Frame size mismatch: current {gray.shape}, previous {self.prev_frame.shape}. Resetting motion filter.")
                self.prev_frame = gray
                return True
            
            frame_diff = cv2.absdiff(gray, self.prev_frame)
            
            # Motion percentage
            motion_percent = np.sum(frame_diff > 30) / (frame.shape[0] * frame.shape[1])
            
            self.prev_frame = gray
            
            # Process frame if sufficient motion or if haven't processed recently
            return motion_percent > self.threshold
        
        except Exception as e:
            logger.warning(f"Error in motion filter: {e}")
            return True


class ValidationNode:
    def __init__(self, zone: UIZone, next_node: Optional['ValidationNode'] = None, description: str = "", min_confidence: float = 0.0, keywords: List[str] = None, score_weight: float = 0.0):
        self.zone = zone
        self.next_node = next_node
        self.description = description
        self.min_confidence = min_confidence
        self.keywords = keywords if keywords is not None else []
        self.score_weight = score_weight

class ValidationChain:
    def __init__(self):
        self.current_step = None
        self.score = 0
        self.first_step = None
        self.start_time = None
        self.end_time = None
        for sequence in SEQUENCE_PATTERNS:
            pattern_info = SEQUENCE_PATTERNS[sequence]
            node = ValidationNode(
                description=sequence,
                min_confidence=pattern_info['minConf'],
                zone=UIZone(pattern_info['zone']),
                keywords=pattern_info['keywords'],
                score_weight=pattern_info['scoreWeight']
            )
            setattr(self, f"{sequence}_node", node)
            if not self.current_step:
                self.current_step = node
                self.first_step = node
    
    def validate(self, detection: OCRDetection) -> Optional[KillEvent]:
        node = self.current_step
        if detection.zone == node.zone and any(keyword in detection.text.lower() for keyword in node.keywords) and detection.confidence >= node.min_confidence:
            self.current_step = node.next_node
            self.score += node.score_weight
            kill_event = KillEvent(
                    timestamp=detection.timestamp,
                    detected_text=detection.text,
                    kill_type=node.description,
                    confidence=detection.confidence,
                    detected_regions=[detection.bbox],
                    raw_ocr_data=[detection]
                )
            # add clean colorful logging here
            logger.info(f"Validated kill event: {kill_event.kill_type}")
            if not self.start_time:
                self.start_time = detection.timestamp
            if self.score >= MIN_SCORE:
                self.end_time = detection.timestamp
                self.current_step = self.first_step
                return kill_event, True
            return kill_event, False
        return None, False

        

    def reset(self):
        self.current_step = self.first_step
        self.score = 0        
        self.start_time = None
    
        
class TemporalDeduplicator:
    """Deduplicates kill events detected across multiple frames."""
    
    def __init__(self, merge_window: float = 2.0):
        """
        Initialize deduplicator.
        
        Args:
            merge_window: Time window (seconds) to merge events
        """
        self.merge_window = merge_window
        self.recent_detections: Dict[str, List[Tuple[float, float, str]]] = defaultdict(list)
        self.confirmed_events: List[KillEvent] = []
    
    def add_detection(self, text: str, timestamp: float, confidence: float) -> bool:
        """
        Add detection and check if it's a new kill.
        
        Args:
            text: Detected kill text
            timestamp: Detection timestamp
            confidence: Confidence score
        
        Returns:
            True if this is a new unique kill, False if duplicate
        """
        # Normalize text for comparison
        normalized = self._normalize_text(text)
        
        # Check for recent similar detections
        for prev_time, prev_conf, prev_text in self.recent_detections[normalized]:
            time_diff = abs(timestamp - prev_time)
            
            if time_diff < self.merge_window:
                # Likely same kill detected multiple times
                # Keep highest confidence version
                if confidence > prev_conf:
                    self.recent_detections[normalized].remove((prev_time, prev_conf, prev_text))
                    self.recent_detections[normalized].append((timestamp, confidence, text))
                
                return False
        
        # New detection
        self.recent_detections[normalized].append((timestamp, confidence, text))
        return True
    
    def _normalize_text(self, text: str) -> str:
        """Normalize text for comparison."""
        return ' '.join(text.lower().split())
    
    def cleanup_old_detections(self, current_time: float):
        """Remove detections older than merge_window."""
        for key in list(self.recent_detections.keys()):
            self.recent_detections[key] = [
                (t, c, txt) for t, c, txt in self.recent_detections[key]
                if current_time - t < self.merge_window * 2
            ]
            
            if not self.recent_detections[key]:
                del self.recent_detections[key]


class UtilsCheck:
    def _resolve_ffmpeg_path(self) -> Optional[str]:
        """
        Resolve the ffmpeg executable path.

        Returns:
            Resolved executable path or None if not found.
        """
        # Prefer explicit config path when provided
        if FFMPEG_PATH:
            if os.path.isabs(FFMPEG_PATH) and os.path.exists(FFMPEG_PATH):
                return FFMPEG_PATH
            resolved = shutil.which(FFMPEG_PATH)
            if resolved:
                return resolved
            logger.warning(
                f"Configured FFMPEG_PATH '{FFMPEG_PATH}' was not found."
                " Falling back to system PATH lookup."
            )

        system_path = shutil.which("ffmpeg")
        if system_path:
            return system_path

        return None

    def _check_gpu_available(self) -> bool:
        """Check if GPU is available for OCR."""
        try:
            import torch
            cuda_available = torch.cuda.is_available()
            
            if cuda_available:
                device_count = torch.cuda.device_count()
                logger.info(f"CUDA available: {device_count} GPU(s) detected")
                
                for i in range(device_count):
                    props = torch.cuda.get_device_properties(i)
                    logger.info(f"  Device {i}: {props.name}")
                
                if self.gpu_device >= device_count:
                    logger.warning(f"GPU device {self.gpu_device} not found (only {device_count} GPU(s) available)")
                    self.gpu_device = 0
                
                return True
            else:
                logger.warning("CUDA not available - using CPU")
                return False
        except ImportError:
            logger.warning("PyTorch not installed - using CPU only")
            return False
        except Exception as e:
            logger.warning(f"Error checking GPU availability: {e}")
            return False
    
    def ffmpeg_exists(self) -> bool:
            """
            Check whether ffmpeg is available on the current system.
            
            Returns:
                True if ffmpeg can be resolved and executed, False otherwise.
            """
            ffmpeg_exec = self._resolve_ffmpeg_path()
            if not ffmpeg_exec:
                return False

            try:
                result = subprocess.run(
                    [ffmpeg_exec, "-version"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=True,
                )
                return result.returncode == 0
            except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
                return False

    def _set_torch_device(self):
        """Set PyTorch device to specified GPU."""
        try:
            import torch
            self.device = torch.device(f"cuda:{self.gpu_device}")
            torch.cuda.set_device(self.gpu_device)
            logger.info(f"PyTorch device set to: {self.device}")

            if hasattr(torch.cuda, 'set_per_process_memory_fraction'):
                try:
                    torch.cuda.set_per_process_memory_fraction(PERF_GPU_MEMORY_FRACTION, self.gpu_device)
                    logger.info(f"GPU memory fraction configured to {PERF_GPU_MEMORY_FRACTION}")
                except Exception as memory_exc:
                    logger.warning(f"Unable to set GPU memory fraction: {memory_exc}")

            torch.backends.cudnn.benchmark = True
            logger.info("cuDNN benchmark mode enabled for GPU inference")

            # Set CUDA environment variables for optimal performance
            import os
            os.environ['CUDA_LAUNCH_BLOCKING'] = '0'  # Asynchronous launches
        except Exception as e:
            logger.warning(f"Could not set torch device: {e}")

class FullScreenOCRKillDetector(UtilsCheck):
    """Main OCR-based kill detection system for Call of Duty."""
    
    def __init__(self, ocr_backend: str = "easyocr", use_gpu: bool = True, gpu_device: int = 0,
                 debug_mode: bool = False, debug_dir: Optional[str] = None, debug_display: bool = False):
        """
        Initialize OCR kill detector.
        
        Args:
            ocr_backend: "easyocr" or "tesseract"
            use_gpu: Force GPU usage (will fallback to CPU if unavailable)
            gpu_device: GPU device index to use (0 = first GPU)
            debug_mode: Enable debug mode with visualizations
            debug_dir: Directory to save debug frames (if None, uses ./debug_ocr)
            debug_display: Display debug frames in real-time using cv2.imshow()
        """
        self.twitch_editor = VerticalVideoConverter(overlay="banners/twitch.png")
        self.kick_editor = VerticalVideoConverter(overlay="banners/kick.png")
        os.makedirs("twitch_clips", exist_ok=True)
        os.makedirs("kick_clips", exist_ok=True)
        self.ocr_backend = ocr_backend
        self.use_gpu = use_gpu
        self.gpu_device = gpu_device
        self.ocr_engine = None
        self.preprocessor = None
        self.scanner = None
        self.parser = OCRKillParser()
        self.motion_filter = None
        self.deduplicator = None
        self.frame_height = None
        self.frame_width = None
        self.gpu_available = False
        self.device = None
        
        # Debug mode settings
        self.debug_mode = debug_mode
        self.debug_dir = debug_dir or (Path.cwd() / "debug_ocr" if debug_mode else None)
        self.debug_visualizer = DebugVisualizer(
            debug_dir=str(self.debug_dir) if self.debug_dir else None,
            display_live=debug_display
        ) if debug_mode else None
        
        #self.kill_sequence_state = 'waiting'
        self.downed_timestamp = None
        self.skip_until = 0
        self.video_path = None
        self.validation_chain = ValidationChain()
        self.buffer_uploader = None
        
        self._initialize_ocr()
        self._init_buffer_uploader()

    def format_mmss(self, timestamp: float) -> str:
        minutes = int(timestamp // 60)
        seconds = int(timestamp % 60)
        return f"{minutes:02d}:{seconds:02d}"

    def _is_valid_clip_timing(self, start_ts: float, duration: float) -> bool:
        """
        Ensures the new clip doesn't overlap with the previous clip's time range
        and enforces a minimum 0.5-second gap between clips.
        """
        # Initialize tracking variable if it doesn't exist yet
        if not hasattr(self, 'last_saved_clip_end'):
            self.last_saved_clip_end = start_ts + timedelta(seconds=duration).total_seconds()
            return True 
        # The new clip must start at least 0.5 seconds AFTER the previous clip ends
        if start_ts < (self.last_saved_clip_end + 0.5):
            return False
            
        return True
    
    def _init_buffer_uploader(self):
        self.buffer_uploader = BufferUploader()
    
    def _initialize_ocr(self):
        """Initialize OCR engine with GPU support."""
        try:
            if self.ocr_backend == "easyocr":
                import easyocr
                logger.info("Initializing EasyOCR engine...")
                
                # Check GPU availability
                self.gpu_available = self._check_gpu_available()
                use_gpu_for_ocr = self.use_gpu and self.gpu_available
                
                if use_gpu_for_ocr:
                    logger.info(f"Using GPU device {self.gpu_device} for OCR")
                    self._set_torch_device()
                
                # Initialize reader with GPU support
                self.ocr_engine = easyocr.Reader(
                    ['en'],
                    gpu=use_gpu_for_ocr,
                    model_storage_directory='./models/ocr',
                    verbose=False
                )
                
                status = "GPU" if use_gpu_for_ocr else "CPU"
                logger.info(f"EasyOCR initialized ({status})")
            
            elif self.ocr_backend == "tesseract":
                import pytesseract
                logger.info("Tesseract OCR configured (CPU-only)")
                self.ocr_engine = pytesseract
            
            else:
                raise ValueError(f"Unknown OCR backend: {self.ocr_backend}")
        
        except Exception as e:
            logger.error(f"Failed to initialize OCR: {e}")
            logger.info("Attempting to initialize with CPU fallback...")
            try:
                import easyocr
                self.ocr_engine = easyocr.Reader(
                    ['en'],
                    gpu=False,
                    model_storage_directory='./models/ocr',
                    verbose=False
                )
                logger.info("EasyOCR initialized (CPU fallback)")
            except Exception as e2:
                logger.error(f"Failed to initialize EasyOCR: {e2}")
                raise
    
    
    def analyze_frame(self, frame: np.ndarray, timestamp: float) -> List[KillEvent]:
        """
        Analyze single frame for kill events.
        """

        if frame is None or frame.size == 0:
            return []

        if timestamp < self.skip_until:
            return []

        # -------------------------
        # INIT
        # -------------------------
        if self.frame_height is None:
            self.frame_height, self.frame_width = frame.shape[:2]
            self.preprocessor = FramePreprocessor()
            self.scanner = AdaptiveRegionScanner(self.frame_width, self.frame_height)
            self.motion_filter = MotionDiffFilter()
            self.deduplicator = TemporalDeduplicator()
            logger.info(f"Detector initialized for {self.frame_width}x{self.frame_height}")

        # -------------------------
        # MOTION FILTER
        # -------------------------
        if not self.motion_filter.should_process_frame(frame):
            log_info(
                logger,
                f"Skipping frame at {self.format_mmss(timestamp)} due to low motion",
                Colors.DIM
            )
            return []

        try:
            kill_events = []
            ocr_detections = []

            # -------------------------
            # MOTION + ZONES
            # -------------------------
            motion_map = self.scanner.detect_motion(
                frame,
                getattr(self, "_prev_frame", None)
            )
            self._prev_frame = frame.copy()

            priority_zones = self.scanner.get_priority_zones(motion_map)

            log_info(
                logger,
                f"Frame @ {self.format_mmss(timestamp)} | zones={len(priority_zones)} | "
                f"motion_zones={sum(motion_map.values())} | skip_until={self.format_mmss(self.skip_until)}",
                Colors.CYAN
            )

            # -------------------------
            # OCR SCAN
            # -------------------------
            for zone_type, zone_region in priority_zones:
                ocr_detections.extend(
                    self._scan_zone(frame, zone_type, zone_region, timestamp)
                )

            if not ocr_detections:
                return []

            # -------------------------
            # DEDUP TRACKING
            # -------------------------
            frame_seen = set()

            for detection in ocr_detections:

                key = (detection.text, detection.zone)

                # global dedup (important fix)
                if hasattr(self, "seen_detections"):
                    if key in self.seen_detections:
                        continue
                    self.seen_detections.add(key)

                # per-frame dedup (extra safety)
                if key in frame_seen:
                    continue
                frame_seen.add(key)

                # -------------------------
                # VALIDATION
                # -------------------------
                event, _ = self.validation_chain.validate(detection)

                if event:
                    kill_events.append(event)

                    # -------------------------
                    # CLIP SAVE (FIXED)
                    # -------------------------
                    if self.validation_chain.score > MIN_SCORE and self.video_path:
                        saved = self._save_clip(self.validation_chain.start_time)
                        self.validation_chain.reset()
                        if saved:
                            logger.info(
                                f"{COLOR_MAGENTA}Kill confirmed at {self.format_mmss(timestamp)}{COLOR_RESET}"
                            )

            # -------------------------
            # DEBUG VISUALIZATION
            # -------------------------
            if self.debug_mode and self.debug_visualizer:

                zone_regions = {
                    zone: info["region"]
                    for zone, info in self.scanner.zones.items()
                }

                debug_frame = self.debug_visualizer.draw_frame_analysis(
                    frame,
                    zone_regions,
                    ocr_detections,
                    timestamp,
                    kill_events
                )

                if not self.debug_visualizer.display_frame(
                    debug_frame,
                    "OCR Kill Detection Debug"
                ):
                    return kill_events

                if (int(timestamp * 30) % 30 == 0) or kill_events:
                    label = f"kills_{len(kill_events)}" if kill_events else "detections"
                    self.debug_visualizer.save_debug_frame(debug_frame, label)

                if kill_events or ocr_detections:
                    self.debug_visualizer.print_detection_summary(
                        ocr_detections,
                        kill_events
                    )

            # -------------------------
            # CLEANUP
            # -------------------------
            if int(timestamp) % 5 == 0:
                self.deduplicator.cleanup_old_detections(timestamp)

            # -------------------------
            # LOGGING
            # -------------------------
            if kill_events:
                log_info(
                    logger,
                    f"Frame {self.format_mmss(timestamp)}s → {len(kill_events)} kill(s) | OCR={len(ocr_detections)}",
                    Colors.BRIGHT_YELLOW
                )
            else:
                log_info(
                    logger,
                    f"Frame {self.format_mmss(timestamp)}s → OCR={len(ocr_detections)} | no kills",
                    Colors.DIM
                )

            return kill_events

        except Exception as e:
            log_error(
                logger,
                f"Error analyzing frame at {self.format_mmss(timestamp)}s",
                str(e)
            )
            return []
            
    def analyze_frames_batch(self, frames_data: List[Tuple[np.ndarray, float]]) -> List[KillEvent]:
        """
        Analyze a batch of frames for kill events.
        """
        if not frames_data:
            return []

        log_info(
            logger,
            f"Analyzing batch of {len(frames_data)} frames "
            f"from {self.format_mmss(frames_data[0][1])} to {self.format_mmss(frames_data[-1][1])}",
            Colors.CYAN
        )

        all_events = []

        # -------------------------
        # INIT ON FIRST BATCH
        # -------------------------
        if self.frame_height is None:
            first_frame = frames_data[0][0]
            if first_frame is not None and first_frame.size > 0:
                self.frame_height, self.frame_width = first_frame.shape[:2]
                self.preprocessor = FramePreprocessor()
                self.scanner = AdaptiveRegionScanner(self.frame_width, self.frame_height)
                self.motion_filter = MotionDiffFilter()
                self.deduplicator = TemporalDeduplicator()
                logger.info(f"Detector initialized for {self.frame_width}x{self.frame_height}")

        # -------------------------
        # PROCESS BATCH
        # -------------------------
        for frame, timestamp in frames_data:

            if frame is None or frame.size == 0:
                continue

            if timestamp < self.skip_until:
                continue

            try:
                ocr_detections = []

                # Motion + zones
                motion_map = self.scanner.detect_motion(
                    frame,
                    getattr(self, "_prev_frame", None)
                )
                self._prev_frame = frame.copy()

                priority_zones = self.scanner.get_priority_zones(motion_map)

                # OCR scan
                for zone_type, zone_region in priority_zones:
                    ocr_detections.extend(
                        self._scan_zone(frame, zone_type, zone_region, timestamp)
                    )

                if not ocr_detections:
                    continue

                # -------------------------
                # PROCESS DETECTIONS
                # -------------------------
                for detection in ocr_detections:

                    # 🔴 GLOBAL DEDUP (required)
                    key = (detection.text, detection.zone)

                    if hasattr(self, "seen_detections"):
                        if key in self.seen_detections:
                            continue
                        self.seen_detections.add(key)

                    # Validate kill logic
                    event, _ = self.validation_chain.validate(detection)

                    if not event:
                        continue

                    all_events.append(event)

                    # -------------------------
                    # CLIP SAVE (FIXED GLOBAL COOLDOWN)
                    # -------------------------
                    if self.validation_chain.score > MIN_SCORE and self.video_path:

                            
                        saved = self._save_clip(self.validation_chain.start_time)
                        self.validation_chain.reset()
                        if saved:
                            logger.info(
                                f"{COLOR_MAGENTA}Kill confirmed at {self.format_mmss(timestamp)}{COLOR_RESET}"
                            )

                # -------------------------
                # DEBUG VISUALIZATION
                # -------------------------
                if self.debug_mode and self.debug_visualizer and ocr_detections:

                    zone_regions = {
                        zone: info["region"]
                        for zone, info in self.scanner.zones.items()
                    }

                    debug_frame = self.debug_visualizer.draw_frame_analysis(
                        frame,
                        zone_regions,
                        ocr_detections,
                        timestamp,
                        all_events
                    )

                    if not self.debug_visualizer.display_frame(
                        debug_frame,
                        "OCR Kill Detection Debug"
                    ):
                        break

                    if all_events:
                        self.debug_visualizer.save_debug_frame(
                            debug_frame,
                            f"kills_{len(all_events)}"
                        )

            except Exception as e:
                log_error(
                    logger,
                    f"Error analyzing frame in batch at {self.format_mmss(timestamp)}s",
                    str(e)
                )
                continue

        # -------------------------
        # CLEANUP
        # -------------------------
        if frames_data:
            self.deduplicator.cleanup_old_detections(frames_data[-1][1])

        return all_events    
    
    def _deduplicate_batch_events(self, batch_events: List[KillEvent], 
                                   existing_events: List[KillEvent], 
                                   time_threshold: float = 1.5) -> List[KillEvent]:
        """
        Deduplicate events within batch and against existing events.
        
        Args:
            batch_events: Events from current batch
            existing_events: Previously detected events
            time_threshold: Time window to consider events as duplicates (seconds)
        
        Returns:
            List of unique events not in existing_events
        """
        if not batch_events:
            return []
        
        unique_events = []
        
        for event in batch_events:
            is_duplicate = False
            
            # Check against existing events
            for existing in existing_events:
                time_diff = abs(event.timestamp - existing.timestamp)
                text_match = event.detected_text.lower() == existing.detected_text.lower()
                
                # Consider as duplicate if within time threshold and similar kill type and text
                if (time_diff < time_threshold and 
                    event.kill_type == existing.kill_type and
                    text_match):
                    is_duplicate = True
                    break
            
            if not is_duplicate:
                # Check against other events in this batch
                for unique in unique_events:
                    time_diff = abs(event.timestamp - unique.timestamp)
                    text_match = event.detected_text.lower() == unique.detected_text.lower()
                    
                    if (time_diff < time_threshold and 
                        event.kill_type == unique.kill_type and
                        text_match):
                        is_duplicate = True
                        break
            
            if not is_duplicate:
                unique_events.append(event)
        
        return unique_events
    
    def _save_clip(self, detection_start_ts: float):
        """
        Saves a 20s clip with a repeating 'Hook' transition.
        
        Sequence:
        1. [0s-2s]: The Hook (2s right before kill)
        2. [2s-20s]: The Main Story (13s leading up to kill + 5s after)
        """
        if not self.video_path:
            return
        
        ffmpeg_exec = self._resolve_ffmpeg_path()
        
        # --- TIMING CALCULATIONS ---
        # Segment 1: The Hook (2 seconds immediately before detection)
        hook_start = max(0, detection_start_ts - 3.0)
        hook_duration = 2.0

        # Segment 2: The Full Story (13s before + 5s after)
        main_start = max(0, detection_start_ts - 13.0)
        main_duration = 18.0 # 13s pre + 5s post

        # --- FILE PATHING ---
        output_dir = "clips_with_hooks"
        os.makedirs(output_dir, exist_ok=True)
        timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(output_dir, f"hook_repeat_{timestamp_str}.mp4")

        # --- FFMPEG FILTER COMPLEX ---
        # Added setpts=PTS-STARTPTS to reset the clock for each segment 
        # so concat doesn't overlap the video and audio streams.
        cmd = [
            ffmpeg_exec,
            "-ss", f"{hook_start:.3f}", "-t", f"{hook_duration:.3f}", "-i", self.video_path, # Input 0: Hook
            "-ss", f"{main_start:.3f}", "-t", f"{main_duration:.3f}", "-i", self.video_path, # Input 1: Main
            "-filter_complex", 
            (
                "[0:v]setpts=PTS-STARTPTS[v0]; "
                "[0:a]asetpts=PTS-STARTPTS[a0]; "
                "[1:v]setpts=PTS-STARTPTS[v1]; "
                "[1:a]asetpts=PTS-STARTPTS[a1]; "
                "[v0][a0][v1][a1] concat=n=2:v=1:a=1 [v][a]"
            ),
            "-map", "[v]", "-map", "[a]",
            "-c:v", "h264_nvenc", # GPU hardware acceleration
            "-preset", "p4",
            "-cq", "20", 
            "-c:a", "aac",
            "-y",
            output_path
        ]

        try:
            # Cooldown check to prevent duplicate processing
            if not self._is_valid_clip_timing(main_start, main_duration):
                return

            log_info(logger, f"Generating hook-repeat clip (20s total)...", Colors.MAGENTA)
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            
            log_success(logger, f"Clip Saved: {output_path}")
            self.last_saved_clip_end = detection_start_ts + 5.0

        except subprocess.CalledProcessError as e:
            log_error(logger, "FFmpeg Hook Export Failed", e.stderr)

            
    def _scan_zone(self, frame: np.ndarray, zone_type: UIZone,
                   zone_region: Tuple[int, int, int, int],
                   timestamp: float) -> List[OCRDetection]:
        """
        Scan a specific zone for OCR text.
        
        Args:
            frame: Video frame
            zone_type: Type of zone
            zone_region: (x, y, w, h) of zone
            timestamp: Frame timestamp
        
        Returns:
            List of OCR detections in zone
        """
        detections = []
        
        try:
            x, y, w, h = zone_region
            roi = frame[y:y+h, x:x+w]
            
            if roi.size == 0:
                return detections
            
            # Get preprocessed variants
            preprocessed = self.preprocessor.preprocess_frame(roi)
            
            # Try multiple preprocessing variants
            successful_variant = False
            for variant_name, variant_frame in preprocessed.items():
                if variant_frame is None or variant_frame.size == 0:
                    continue
                    
                try:
                    ocr_results = self._run_ocr(variant_frame)
                    
                    for result in ocr_results:
                        text = result[1].lower().strip()
                        confidence = result[2]
                        
                        # Skip low confidence or very short text
                        if confidence < 0.3 or len(text) < 2:
                            continue
                        
                        # Create detection with absolute frame coordinates
                        abs_x = x + int(result[0][0][0])
                        abs_y = y + int(result[0][0][1])
                        box_w = int(result[0][2][0] - result[0][0][0])
                        box_h = int(result[0][2][1] - result[0][0][1])
                        
                        detection = OCRDetection(
                            text=text,
                            confidence=confidence,
                            bbox=(abs_x, abs_y, box_w, box_h),
                            zone=zone_type,
                            timestamp=timestamp
                        )
                        detections.append(detection)
                        
                        if confidence >= 0.75:
                            successful_variant = True
                    
                    if successful_variant:
                        break
                except Exception as e:
                    logger.debug(f"OCR error on {variant_name}: {e}")
                    continue
            
            return detections
        
        except Exception as e:
            logger.warning(f"Error scanning zone {zone_type}: {e}")
            return detections
    
    def _run_ocr(self, frame: np.ndarray) -> List:
        """
        Run OCR on frame.
        
        Args:
            frame: Preprocessed frame (grayscale)
        
        Returns:
            OCR results from engine
        """
        if self.ocr_backend == "easyocr":
            results = self.ocr_engine.readtext(frame, detail=1)
            return results
        
        elif self.ocr_backend == "tesseract":
            import pytesseract
            data = pytesseract.image_to_data(frame, output_type=pytesseract.Output.DICT)
            # Convert to EasyOCR-like format
            results = []
            for i in range(len(data['text'])):
                if data['text'][i].strip():
                    x, y = data['left'][i], data['top'][i]
                    w, h = data['width'][i], data['height'][i]
                    conf = int(data['conf'][i]) / 100.0
                    text = data['text'][i].strip()
                    results.append(([[x, y], [x+w, y], [x+w, y+h], [x, y+h]], text, conf))
            
            return results
        
        return []
    
    def _resize_frame_for_performance(self, frame: np.ndarray) -> np.ndarray:
        if frame is None or frame.size == 0:
            return frame
        if PERF_MAX_SCAN_WIDTH and frame.shape[1] > PERF_MAX_SCAN_WIDTH:
            scale = PERF_MAX_SCAN_WIDTH / frame.shape[1]
            new_size = (PERF_MAX_SCAN_WIDTH, int(frame.shape[0] * scale))
            return cv2.resize(frame, new_size, interpolation=cv2.INTER_AREA)
        return frame
    
    def detect_kills_in_video(self, video_path: str, max_frames: Optional[int] = None, 
                              frame_skip: Optional[int] = None, start_frame: int = START_FRAME, 
                              end_frame: Optional[int] = END_FRAME) -> List[KillEvent]:
        """
        Detect all kill events in a video using full-frame OCR.
        
        Args:
            video_path: Path to video file
            max_frames: Maximum frames to process (None = all)
            frame_skip: Skip N frames between processing (for performance, None = auto 10/sec)
            start_frame: Frame number to start processing from (default: 0)
            end_frame: Frame number to stop processing at (None = end of video)
        
        Returns:
            List of detected KillEvent objects
        """
        log_section(logger, "🎬 OCR-BASED KILL DETECTION START")
        logger.info(f"Processing video: {Colors.CYAN}{video_path}{Colors.RESET}")
        # Log batch processing info
        use_batch = FRAME_BATCH > 0
        if use_batch:
            log_info(logger, f"Batch processing ENABLED - Processing {Colors.BRIGHT_YELLOW}{FRAME_BATCH}{Colors.RESET} frames at a time", Colors.GREEN)
        else:
            log_info(logger, "Frame-by-frame processing mode", Colors.YELLOW)
        
        self.video_path = video_path
        
        if self.debug_mode:
            logger.info(f"{Colors.BRIGHT_CYAN}DEBUG MODE ENABLED{Colors.RESET} - Output: {self.debug_dir}")
        
        if start_frame > 0 or end_frame:
            logger.info(f"Frame range: {Colors.CYAN}{start_frame}{Colors.RESET} to {Colors.CYAN}{end_frame if end_frame else 'end'}{Colors.RESET}")
        
        all_events = []
        frame_count = 0
        processed_count = 0
        
        try:
            container = av.open(video_path)
            stream = container.streams.video[0]
            fps = float(stream.average_rate)
            
            if frame_skip is None:
                frame_skip = max(1, int(fps / DETECTION_FPS))  # 10 frames per second
            
            total_frames = stream.frames
            if not total_frames or total_frames <= 0:
                dur_sec = float(container.duration * av.time_base)
                total_frames = max(1, int(dur_sec * fps))
            
            logger.info(
                f"Video: {Colors.GREEN}{fps:.1f} fps{Colors.RESET} | "
                f"Skip: {Colors.ORANGE}{frame_skip}{Colors.RESET} | "
                f"Total frames: {Colors.GREEN}{total_frames}{Colors.RESET}"
            )
            log_info(logger, f"Opened video stream and ready to process frames", Colors.CYAN)
            
            # Batch processing mode
            if use_batch:
                batch_frames = []
                batch_num = 0
                
                for av_frame in container.decode(stream):
                    # Check if we've reached the end frame
                    if end_frame and frame_count >= end_frame:
                        break
                    
                    # Check if we've reached max_frames
                    if max_frames and processed_count >= max_frames:
                        break
                    
                    # Skip frames before start_frame
                    if frame_count < start_frame:
                        frame_count += 1
                        continue
                    
                    # Convert PyAV frame to numpy
                    try:
                        frame = av_frame.to_ndarray(format='bgr24')
                    except:
                        frame_count += 1
                        continue
                    
                    # Skip frames for performance
                    if (frame_count - start_frame) % frame_skip != 0:
                        frame_count += 1
                        continue
                    
                    # Resize large frames to speed OCR
                    frame = self._resize_frame_for_performance(frame)
                    
                    # Calculate timestamp
                    timestamp = frame_count / fps
                    
                    # Add to batch
                    batch_frames.append((frame, timestamp))
                    
                    # Process batch when full
                    if len(batch_frames) >= FRAME_BATCH:
                        batch_num += 1
                        log_batch_info(logger, batch_num, FRAME_BATCH, len(all_events))
                        batch_events = self.analyze_frames_batch(batch_frames)
                        
                        # Deduplicate within batch and against all events
                        new_events = self._deduplicate_batch_events(batch_events, all_events)
                        all_events.extend(new_events)
                        
                        if new_events:
                            logger.info(f"{Colors.BRIGHT_GREEN}→ Batch {batch_num}: {len(new_events)} unique kill(s) detected{Colors.RESET}")
                        
                        batch_frames = []
                        processed_count += FRAME_BATCH
                    else:
                        processed_count += 1
                    
                    frame_count += 1
                    
                    # Log progress every 100 frames
                    if processed_count % 100 == 0:
                        frames_target = end_frame if end_frame is not None else total_frames
                        frames_left = max(0, frames_target - frame_count) if frames_target else 0
                        percent = (processed_count / frames_target * 100) if frames_target else 0
                        time_left_sec = (frames_left / fps) if fps > 0 else 0
                        time_left_mmss = self.format_mmss(time_left_sec)
                        current_time_mmss = self.format_mmss(frame_count / fps) if fps > 0 else "00:00"
                        
                        logger.info(
                            f"{Colors.CYAN}[Progress]{Colors.RESET} "
                            f"Time: {Colors.BLUE}{current_time_mmss}{Colors.RESET} | "
                            f"Kills: {Colors.BRIGHT_YELLOW}{len(all_events):3d}{Colors.RESET} | "
                            f"Left: {Colors.ORANGE}{time_left_mmss}{Colors.RESET} | "
                            f"Progress: {percent:5.1f}%"
                        )
                
                # Process remaining frames in the last batch
                if batch_frames:
                    batch_num += 1
                    log_batch_info(logger, batch_num, len(batch_frames), len(all_events))
                    batch_events = self.analyze_frames_batch(batch_frames)
                    new_events = self._deduplicate_batch_events(batch_events, all_events)
                    all_events.extend(new_events)
                    
                    if new_events:
                        logger.info(f"{Colors.BRIGHT_GREEN}→ Final batch {batch_num}: {len(new_events)} unique kill(s) detected{Colors.RESET}")
                    
                    processed_count += len(batch_frames)
            else:
                # Frame-by-frame processing mode (original behavior)
                frame_batch_count = 0
                for av_frame in container.decode(stream):
                    # Check if we've reached the end frame
                    if end_frame and frame_count >= end_frame:
                        break
                    
                    # Check if we've reached max_frames
                    if max_frames and processed_count >= max_frames:
                        break
                    
                    # Skip frames before start_frame
                    if frame_count < start_frame:
                        frame_count += 1
                        continue
                    
                    # Convert PyAV frame to numpy
                    try:
                        frame = av_frame.to_ndarray(format='bgr24')
                    except:
                        frame_count += 1
                        continue
                    
                    # Skip frames for performance
                    if (frame_count - start_frame) % frame_skip != 0:
                        frame_count += 1
                        continue
                    
                    # Resize large frames to speed OCR
                    frame = self._resize_frame_for_performance(frame)
                    
                    # Calculate timestamp
                    timestamp = frame_count / fps
                    
                    # Analyze frame
                    events = self.analyze_frame(frame, timestamp)
                    all_events.extend(events)
                    
                    frame_count += 1
                    processed_count += 1
                    
                    # Log progress every 100 frames
                    if processed_count % 100 == 0:
                        frames_target = end_frame if end_frame is not None else total_frames
                        frames_left = max(0, frames_target - frame_count) if frames_target else 0
                        percent = (processed_count / frames_target * 100) if frames_target else 0
                        
                        logger.info(
                            f"{Colors.CYAN}[Progress]{Colors.RESET} "
                            f"Frames: {Colors.BLUE}{processed_count:6d}{Colors.RESET}/{Colors.BLUE}{frames_target}{Colors.RESET} | "
                            f"Kills: {Colors.BRIGHT_YELLOW}{len(all_events):3d}{Colors.RESET} | "
                            f"Left: {Colors.ORANGE}{frames_left:6d}{Colors.RESET} | "
                            f"Progress: {percent:5.1f}%"
                        )
            
            container.close()
            
            # Print final summary with colors
            log_section(logger, "📊 VIDEO ANALYSIS COMPLETE")
            
            logger.info(f"Frame range analyzed: {Colors.CYAN}{start_frame}{Colors.RESET} to {Colors.CYAN}{frame_count - 1}{Colors.RESET}")
            logger.info(f"Frames processed: {Colors.BLUE}{processed_count}{Colors.RESET}")
            logger.info(f"Total frames in video: {Colors.BLUE}{total_frames}{Colors.RESET}")
            
            if all_events:
                logger.info(f"{Colors.BRIGHT_GREEN}Kill events detected: {len(all_events)}{Colors.RESET}")
            else:
                logger.info(f"{Colors.YELLOW}No kill events detected{Colors.RESET}")
            
            logger.info("")
            
            if all_events:
                log_section(logger, f"🎯 DETECTED KILLS ({len(all_events)})")
                for i, event in enumerate(sorted(all_events, key=lambda x: x.timestamp), 1):
                    log_kill_event(logger, event, i, len(all_events))
                logger.info("")
            
            if self.debug_mode and self.debug_visualizer:
                logger.info(f"{Colors.CYAN}Debug frames saved to: {self.debug_dir}{Colors.RESET}")
                logger.info(f"{Colors.DIM}Review detections in saved debug images (green=high confidence, orange=medium, red=low){Colors.RESET}")
            
            log_section(logger, "✓ PROCESS FINISHED")
            
            return sorted(all_events, key=lambda x: x.timestamp)
        
        except Exception as e:
            log_error(logger, "Error during video analysis", str(e))
            return all_events