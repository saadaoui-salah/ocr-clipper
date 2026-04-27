# split video into 30sec - 1min chunks using ffmpeg
import os
import subprocess
import logging
from config import FFMPEG_PATH, CHUNK_LENGTH

logger = logging.getLogger(__name__)


def split_video(video_path: str, chunk_length: int = CHUNK_LENGTH, output_folder: str = None):
    """
    Split a video into chunks using ffmpeg.

    Args:
        video_path: Path to the input video file
        chunk_length: Length of each chunk in seconds (default: 30)
        output_folder: Folder to store chunks (default: same as video, in 'chunks' subfolder)
    """
    # Create folder where to store chunks if it doesn't exist
    if output_folder is None:
        output_folder = os.path.join(os.path.dirname(video_path), "chunks")

    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    # Generate output pattern
    output_pattern = os.path.join(output_folder, "chunk_%03d.mp4")

    try:
        logger.info(f"Splitting video into {chunk_length}s chunks: {video_path}")
        command = [
            FFMPEG_PATH,
            "-i",
            video_path,
            "-c",
            "copy",
            "-map",
            "0",
            "-segment_time",
            str(chunk_length),
            "-f",
            "segment",
            output_pattern,
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=3600,
        )

        if result.returncode == 0:
            # Count created chunks
            chunks = [f for f in os.listdir(output_folder) if f.startswith("chunk_")]
            logger.info(f"Successfully created {len(chunks)} chunks in {output_folder}")
            return output_folder
        else:
            logger.error(f"ffmpeg error: {result.stderr}")
            return None

    except subprocess.TimeoutExpired:
        logger.error("Video splitting timeout")
        return None
    except Exception as e:
        logger.error(f"Error splitting video: {e}")
        return None
