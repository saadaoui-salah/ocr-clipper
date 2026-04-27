"""Utility functions for the AI clip maker."""

import os
import json
from pathlib import Path
from typing import List, Dict
import logging

logger = logging.getLogger(__name__)


def cleanup_temp_files(downloads_dir: str, keep_videos: bool = False):
    """
    Clean up temporary files from the downloads directory.

    Args:
        downloads_dir: Path to the downloads directory
        keep_videos: If True, keep the downloaded video files
    """
    try:
        if not os.path.exists(downloads_dir):
            logger.warning(f"Downloads directory not found: {downloads_dir}")
            return

        # Clean up chunk files
        chunks_dir = os.path.join(downloads_dir, "chunks")
        if os.path.exists(chunks_dir):
            for file in os.listdir(chunks_dir):
                if file.startswith("chunk_"):
                    file_path = os.path.join(chunks_dir, file)
                    os.remove(file_path)
            logger.info(f"Cleaned up chunk files in {chunks_dir}")

        # Optionally clean up source videos
        if keep_videos:
            logger.info("Keeping video files as requested")
        else:
            for file in os.listdir(downloads_dir):
                if file.endswith(".mp4") and file != "stream.mp4":
                    file_path = os.path.join(downloads_dir, file)
                    os.remove(file_path)
            logger.info("Cleaned up video files")

    except Exception as e:
        logger.error(f"Error during cleanup: {e}")


def load_clip_metadata(metadata_file: str) -> List[Dict]:
    """
    Load clip metadata from a JSON file.

    Args:
        metadata_file: Path to the metadata JSON file

    Returns:
        List of clip metadata dictionaries
    """
    try:
        if not os.path.exists(metadata_file):
            logger.warning(f"Metadata file not found: {metadata_file}")
            return []

        with open(metadata_file, "r") as f:
            metadata = json.load(f)
        logger.info(f"Loaded metadata for {len(metadata)} clips")
        return metadata

    except Exception as e:
        logger.error(f"Error loading metadata: {e}")
        return []


def get_total_clips_size(clips: List[Dict]) -> float:
    """
    Calculate total size of all clips in megabytes.

    Args:
        clips: List of clip info dictionaries

    Returns:
        Total size in megabytes
    """
    total_bytes = sum([clip.get("file_size", 0) for clip in clips])
    return total_bytes / 1024 / 1024


def verify_cli_dependencies():
    """
    Verify that required CLI tools are installed and accessible.

    Returns:
        Dictionary with dependency check results
    """
    import subprocess

    dependencies = {
        "ffmpeg": False,
        "streamlink": False,
    }

    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, timeout=5)
        dependencies["ffmpeg"] = True
        logger.info("✓ ffmpeg is installed")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        logger.warning("✗ ffmpeg not found. Install from: https://ffmpeg.org/download.html")

    try:
        subprocess.run(["streamlink", "--version"], capture_output=True, timeout=5)
        dependencies["streamlink"] = True
        logger.info("✓ streamlink is installed")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        logger.warning("✗ streamlink not found. Install with: pip install streamlink")

    return dependencies
