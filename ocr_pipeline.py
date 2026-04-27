"""
Production OCR-based kill detection pipeline for Call of Duty.
Integrates the full-screen OCR system with video processing utilities.
"""

import logging
import os
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass, asdict
import json
from datetime import datetime
from detect_kills_ocr import FullScreenOCRKillDetector, KillEvent
from colorful_logs import Colors, log_success, log_error, log_warning, log_info, log_section
from config import (
    CHUNKS_DIR, CLIP_AFTER_EVENT, CLIPS_DIR, CLIP_BEFORE_EVENT,
    CLIP_DURATION
)

logger = logging.getLogger(__name__)


@dataclass
class ClipMetadata:
    """Metadata for an extracted clip."""
    timestamp: float
    kill_type: str
    detected_text: str
    player_names: Optional[str]
    confidence: float
    video_path: str
    start_time: float
    end_time: float
    clip_path: Optional[str] = None


class OCRBasedClipExtractor:
    """Extracts clips from videos based on OCR-detected kill events."""
    
    def __init__(self, ocr_backend: str = "easyocr", use_gpu: bool = True, gpu_device: int = 0):
        """
        Initialize clip extractor.
        
        Args:
            ocr_backend: "easyocr" or "tesseract"
            use_gpu: Use GPU acceleration if available
            gpu_device: GPU device index (0 = first GPU)
        """
        self.detector = FullScreenOCRKillDetector(
            ocr_backend=ocr_backend,
            use_gpu=use_gpu,
            gpu_device=gpu_device
        )
        self.clips_metadata = []
    
    def process_video(self, video_path: str, max_frames: Optional[int] = None,
                     frame_skip: int = 2) -> List[KillEvent]:
        """
        Process video and detect kill events.
        
        Args:
            video_path: Path to video file
            max_frames: Max frames to process (None = all)
            frame_skip: Skip N frames between processing
        
        Returns:
            List of detected kill events
        """
        logger.info(f"Processing video: {video_path}")
        logger.info(f"Frame skip: {frame_skip}, Max frames: {max_frames}")
        
        # Run OCR detection
        kill_events = self.detector.detect_kills_in_video(
            video_path,
            max_frames=max_frames,
            frame_skip=frame_skip
        )
        
        logger.info(f"Detected {len(kill_events)} kill events")
        return kill_events
    
    def generate_clip_metadata(self, kill_events: List[KillEvent],
                              video_path: str) -> List[ClipMetadata]:
        """
        Generate clip metadata from kill events.
        
        Args:
            kill_events: List of detected kill events
            video_path: Path to source video
        
        Returns:
            List of clip metadata objects
        """
        clip_metadata = []
        
        for event in kill_events:
            start_time = max(0, event.timestamp - CLIP_BEFORE_EVENT)
            end_time = event.timestamp + CLIP_AFTER_EVENT
            
            metadata = ClipMetadata(
                timestamp=event.timestamp,
                kill_type=event.kill_type,
                detected_text=event.detected_text,
                player_names=event.player_name,
                confidence=event.confidence,
                video_path=video_path,
                start_time=start_time,
                end_time=end_time
            )
            
            clip_metadata.append(metadata)
        
        self.clips_metadata.extend(clip_metadata)
        return clip_metadata
    
    def save_metadata(self, output_file: Optional[str] = None) -> str:
        """
        Save clip metadata to JSON file.
        
        Args:
            output_file: Output file path (auto-generated if None)
        
        Returns:
            Path to saved metadata file
        """
        if not output_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = os.path.join(CLIPS_DIR, f"kill_events_{timestamp}.json")
        
        # Create directory if needed
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        
        # Convert to dictionaries for JSON serialization
        metadata_dicts = [
            {
                **asdict(meta),
                'timestamp': float(meta.timestamp),
                'start_time': float(meta.start_time),
                'end_time': float(meta.end_time),
                'confidence': float(meta.confidence)
            }
            for meta in self.clips_metadata
        ]
        
        with open(output_file, 'w') as f:
            json.dump(metadata_dicts, f, indent=2)
        
        log_success(logger, f"Metadata saved to: {Colors.BLUE}{output_file}{Colors.RESET}")
        return output_file
    
    def extract_clips_ffmpeg(self, use_gpu: bool = False) -> List[str]:
        """
        Extract clips using FFmpeg.
        
        Args:
            use_gpu: Use GPU acceleration if available
        
        Returns:
            List of extracted clip paths
        """
        import subprocess
        from config import FFMPEG_PATH
        
        clip_paths = []
        os.makedirs(CLIPS_DIR, exist_ok=True)
        
        for i, meta in enumerate(self.clips_metadata):
            clip_name = (f"kill_{i:04d}_{meta.kill_type}_"
                        f"{meta.timestamp:.1f}s.mp4")
            clip_path = os.path.join(CLIPS_DIR, clip_name)
            
            # Build FFmpeg command
            cmd = [FFMPEG_PATH, '-i', meta.video_path]
            
            # Add GPU encoding if requested
            if use_gpu:
                cmd.extend(['-c:v', 'h264_nvenc', '-c:a', 'aac'])
            
            cmd.extend([
                '-ss', str(meta.start_time),
                '-to', str(meta.end_time),
                '-c:v', 'copy',
                '-c:a', 'copy',
                '-y',
                clip_path
            ])
            
            try:
                logger.info(
                    f"Extracting clip {Colors.CYAN}{i+1}{Colors.RESET}/{Colors.CYAN}{len(self.clips_metadata)}{Colors.RESET} "
                    f"({Colors.YELLOW}{meta.kill_type}{Colors.RESET} at {Colors.MAGENTA}{meta.timestamp:.1f}s{Colors.RESET})"
                )
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                
                if result.returncode == 0 and os.path.exists(clip_path):
                    meta.clip_path = clip_path
                    clip_paths.append(clip_path)
                    log_success(logger, f"Clip created: {clip_name}")
                else:
                    log_error(logger, f"Failed to extract clip: {clip_name}", result.stderr)
            
            except subprocess.TimeoutExpired:
                log_error(logger, f"Clip extraction timed out: {clip_name}")
            except Exception as e:
                logger.error(f"  ✗ Error extracting clip: {e}")
        
        logger.info(f"Extracted {len(clip_paths)} clips successfully")
        return clip_paths


class BatchProcessor:
    """Process multiple videos in batch."""
    
    def __init__(self, ocr_backend: str = "easyocr", use_gpu: bool = True, gpu_device: int = 0):
        """
        Initialize batch processor.
        
        Args:
            ocr_backend: "easyocr" or "tesseract"
            use_gpu: Use GPU acceleration if available
            gpu_device: GPU device index (0 = first GPU)
        """
        self.extractor = OCRBasedClipExtractor(
            ocr_backend=ocr_backend,
            use_gpu=use_gpu,
            gpu_device=gpu_device
        )
        self.all_events = []
    
    def process_videos(self, video_files: List[str], frame_skip: int = 2) -> int:
        """
        Process multiple video files.
        
        Args:
            video_files: List of video file paths
            frame_skip: Skip N frames between processing
        
        Returns:
            Total number of kill events detected
        """
        total_events = 0
        
        for i, video_path in enumerate(video_files, 1):
            logger.info(f"\n{'='*80}")
            logger.info(f"Processing video {i}/{len(video_files)}: {Path(video_path).name}")
            logger.info(f"{'='*80}")
            
            try:
                # Detect kills
                events = self.extractor.process_video(video_path, frame_skip=frame_skip)
                
                # Generate metadata
                metadata = self.extractor.generate_clip_metadata(events, video_path)
                
                logger.info(f"Generated metadata for {len(metadata)} clips")
                total_events += len(events)
            
            except Exception as e:
                logger.error(f"Error processing {video_path}: {e}", exc_info=True)
        
        return total_events
    
    def extract_all_clips(self, use_gpu: bool = False) -> int:
        """
        Extract all detected clips.
        
        Args:
            use_gpu: Use GPU acceleration
        
        Returns:
            Number of clips extracted
        """
        clip_paths = self.extractor.extract_clips_ffmpeg(use_gpu=use_gpu)
        return len(clip_paths)
    
    def save_report(self, output_dir: Optional[str] = None) -> str:
        """
        Save processing report.
        
        Args:
            output_dir: Output directory (default: CLIPS_DIR)
        
        Returns:
            Path to report file
        """
        if output_dir is None:
            output_dir = CLIPS_DIR
        
        os.makedirs(output_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_file = os.path.join(output_dir, f"report_{timestamp}.json")
        
        # Create summary
        summary = {
            'timestamp': timestamp,
            'total_clips': len(self.extractor.clips_metadata),
            'kill_types_distribution': {},
            'metadata_file': self.extractor.save_metadata()
        }
        
        # Count kill types
        for meta in self.extractor.clips_metadata:
            kill_type = meta.kill_type
            summary['kill_types_distribution'][kill_type] = (
                summary['kill_types_distribution'].get(kill_type, 0) + 1
            )
        
        with open(report_file, 'w') as f:
            json.dump(summary, f, indent=2)
        
        logger.info(f"Report saved to: {report_file}")
        return report_file
