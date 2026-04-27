"""Clip extraction module for extracting clips around kill events."""

import os
import subprocess
import logging
from typing import List, Dict
import av
import json
from pathlib import Path
from detect_kills import KillEvent
from colorful_logs import Colors, log_success, log_error, log_warning, log_info
from config import (
    FFMPEG_PATH,
    CLIPS_DIR,
    CLIP_DURATION,
    CLIP_BEFORE_EVENT,
    CLIP_AFTER_EVENT,
)

logger = logging.getLogger(__name__)


class ClipExtractor:
    """Extracts video clips around detected kill events."""

    def __init__(self, video_path: str):
        """
        Initialize the clip extractor.

        Args:
            video_path: Path to the source video file.
        """
        self.video_path = video_path
        self.video_duration = self._get_video_duration()

    def _get_video_duration(self) -> float:
        """Get the total duration of the video in seconds."""
        try:
            container = av.open(self.video_path)
            stream = container.streams.video[0]
            duration = float(stream.duration * stream.time_base)
            container.close()
            return duration
        except Exception as e:
            log_error(logger, f"Error getting video duration", str(e))
            return 0

    def extract_clips(self, kill_events: List[KillEvent]) -> List[Dict]:
        """
        Extract clips around kill events.

        Args:
            kill_events: List of detected kill events.

        Returns:
            List of dicts with clip info (path, timestamp, confidence).
        """
        extracted_clips = []

        for i, event in enumerate(kill_events):
            try:
                # Calculate clip boundaries
                start_time = max(0, event.timestamp - CLIP_BEFORE_EVENT)
                end_time = min(self.video_duration, event.timestamp + CLIP_AFTER_EVENT)
                duration = end_time - start_time

                # Skip if clip is too short
                if duration < 1:
                    log_warning(logger, f"Skipping kill event at {Colors.MAGENTA}{event.timestamp:.2f}s{Colors.RESET}: clip too short")
                    continue

                # Generate clip filename
                clip_filename = f"kill_{i+1:03d}_{event.timestamp:.1f}s.mp4"
                clip_path = os.path.join(CLIPS_DIR, clip_filename)

                # Extract clip using ffmpeg
                self._extract_clip_ffmpeg(start_time, duration, clip_path)

                # Verify clip was created
                if os.path.exists(clip_path) and os.path.getsize(clip_path) > 0:
                    clip_info = {
                        "path": clip_path,
                        "timestamp": event.timestamp,
                        "confidence": event.confidence,
                        "detection_type": event.detection_type,
                        "details": event.details,
                        "file_size": os.path.getsize(clip_path),
                    }
                    extracted_clips.append(clip_info)
                    file_size_mb = clip_info["file_size"] / 1024 / 1024
                    logger.info(
                        f"Extracted {Colors.CYAN}[{i+1}/{len(kill_events)}]{Colors.RESET} "
                        f"{Colors.BLUE}{clip_filename}{Colors.RESET} "
                        f"| Confidence: {Colors.GREEN}{event.confidence:.2f}{Colors.RESET} "
                        f"| Type: {Colors.YELLOW}{event.detection_type}{Colors.RESET} "
                        f"| Size: {Colors.MAGENTA}{file_size_mb:.1f}MB{Colors.RESET}"
                    )
                else:
                    log_error(logger, f"Failed to create clip: {clip_path}")

            except Exception as e:
                log_error(logger, f"Error extracting clip for event at {event.timestamp:.2f}s", str(e))

        return extracted_clips

    def _extract_clip_ffmpeg(self, start_time: float, duration: float, output_path: str):
        """
        Extract a clip using ffmpeg.

        Args:
            start_time: Start time in seconds.
            duration: Duration of the clip in seconds.
            output_path: Path to save the output clip.
        """
        command = [
            FFMPEG_PATH,
            "-ss",
            str(start_time),
            "-i",
            self.video_path,
            "-t",
            str(duration),
            "-c",
            "copy",
            "-y",
            output_path,
        ]

        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=300
            )
            if result.returncode != 0:
                logger.error(f"ffmpeg error: {result.stderr}")
        except subprocess.TimeoutExpired:
            logger.error(f"ffmpeg timeout while extracting clip: {output_path}")
        except Exception as e:
            logger.error(f"Error running ffmpeg: {e}")

    def save_clip_metadata(self, clips: List[Dict], metadata_file: str = None):
        """
        Save clip metadata to a JSON file.

        Args:
            clips: List of clip info dicts.
            metadata_file: Path to save metadata. Defaults to downloads/clips/metadata.json
        """
        if metadata_file is None:
            metadata_file = os.path.join(CLIPS_DIR, "metadata.json")

        try:
            with open(metadata_file, "w") as f:
                json.dump(clips, f, indent=2)
            logger.info(f"Saved clip metadata to {metadata_file}")
        except Exception as e:
            logger.error(f"Error saving clip metadata: {e}")
