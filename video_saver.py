import os
import subprocess
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class VideoSaver:
    def __init__(self, ffmpeg_path: Optional[str] = None, editor=True):
        self.ffmpeg_path = ffmpeg_path
        self.editor = editor
        self.clips_dir = "clips"
        os.makedirs(self.clips_dir, exist_ok=True)

    def _resolve_ffmpeg_path(self) -> Optional[str]:
        if self.ffmpeg_path and os.path.exists(self.ffmpeg_path):
            return self.ffmpeg_path
        
        common_paths = [
            r"C:\ffmpeg\ffmpeg.exe",
            r"C:\ffmpeg\bin\ffmpeg.exe",
            "ffmpeg",
            "ffmpeg.exe"
        ]
        
        for path in common_paths:
            if os.path.exists(path) or self._command_exists(path):
                return path
        
        return None

    @staticmethod
    def _command_exists(cmd: str) -> bool:
        try:
            subprocess.run(['where', cmd] if os.name == 'nt' else ['which', cmd],
                         capture_output=True, check=True)
            return True
        except:
            return False

    def save_clip(self, video_path: str, start_ts: float, end_ts: float) -> Optional[str]:
        if not video_path:
            return None
        
        ffmpeg_exec = self._resolve_ffmpeg_path()
        if not ffmpeg_exec:
            logger.error(
                "FFmpeg executable not found. Install ffmpeg or set FFMPEG_PATH in config.py. "
                "Example: FFMPEG_PATH = r'C:\\ffmpeg\\bin\\ffmpeg.exe'"
            )
            return None

        duration = end_ts - start_ts
        output_path = os.path.join(self.clips_dir, f"kill_{int(start_ts)}_{int(end_ts)}.mp4")

        if os.path.exists(output_path):
            return output_path

        cmd = [
            ffmpeg_exec,
            "-ss", str(start_ts),
            "-i", video_path,
            "-t", str(duration),
            "-c", "copy",
            "-y",
            output_path,
        ]
        
        try:
            result = subprocess.run(cmd, check=True, capture_output=True, text=True)
            logger.info(f"Saved clip: {output_path}")
            
            if self.editor:
                converted_path = output_path.replace(".mp4", "_converted.mp4")
                self.editor.convert(output_path, converted_path)
                logger.info(f"Saved clip converted: {converted_path}")
                return converted_path
            
            return output_path

        except FileNotFoundError:
            logger.error(
                "FFmpeg executable could not be started. "
                "Verify the path in config.py or that ffmpeg is installed and on PATH."
            )
        except subprocess.CalledProcessError as e:
            stderr = e.stderr.strip() if isinstance(e.stderr, str) else e.stderr.decode(errors='ignore')
            logger.error(f"Failed to save clip: {stderr}")
        
        return None
