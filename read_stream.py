import os
import logging
import subprocess
from pathlib import Path
from config import DOWNLOADS_DIR, DEFAULT_OBS_PATH, STREAM_TIMEOUT

logger = logging.getLogger(__name__)


def download_stream(stream_url: str, video_name: str = "stream") -> str:
    """
    Download a Twitch stream or video.

    Args:
        stream_url: URL to the Twitch VOD or stream
        video_name: Name for the saved video file

    Returns:
        Path to the downloaded video file
    """
    # Create folder where to store streams if it doesn't exist
    if not os.path.exists(DOWNLOADS_DIR):
        os.makedirs(DOWNLOADS_DIR)

    output_file = os.path.join(DOWNLOADS_DIR, f"{video_name}.mp4")

    try:
        # Use streamlink to download the stream
        command = ["streamlink", stream_url, "best", "-o", output_file]

        logger.info(f"Starting download from {stream_url}...")
        result = subprocess.run(
            command,
            timeout=STREAM_TIMEOUT,
            capture_output=True,
            text=True,
        )

        if result.returncode == 0:
            if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
                logger.info(f"Successfully downloaded stream to {output_file}")
                return output_file
            else:
                logger.error(f"Download completed but file is empty or missing")
                return None
        else:
            logger.error(f"Streamlink error: {result.stderr}")
            return None

    except subprocess.TimeoutExpired:
        logger.error(f"Download timeout after {STREAM_TIMEOUT} seconds")
        return None
    except FileNotFoundError:
        logger.error("Streamlink not found. Please install it: pip install streamlink")
        return None
    except Exception as e:
        logger.error(f"Error downloading stream: {e}")
        return None


def get_stream(folder_path: str = None) -> list:
    """
    Get list of MP4 videos from OBS output folder or specified folder.

    Args:
        folder_path: Path to search for videos. Defaults to DEFAULT_OBS_PATH.

    Returns:
        List of video file paths sorted by modification time (newest first)
    """
    if folder_path is None:
        folder_path = DEFAULT_OBS_PATH

    if not os.path.exists(folder_path):
        logger.warning(f"Folder not found: {folder_path}")
        return []

    try:
        videos = [
            os.path.join(folder_path, f)
            for f in os.listdir(folder_path)
            if f.endswith(".mp4") or f.endswith(".mkv") and os.path.isfile(os.path.join(folder_path, f))
        ]

        # Sort by modification time (newest first)
        videos.sort(key=lambda x: os.path.getmtime(x), reverse=True)

        logger.info(f"Found {len(videos)} video(s) in {folder_path}")
        return videos

    except Exception as e:
        logger.error(f"Error scanning folder {folder_path}: {e}")
        return []