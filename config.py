"""Configuration settings for the AI clip maker."""

import os

# Directory paths
DOWNLOADS_DIR = os.path.join(os.path.dirname(__file__), "downloads")
CHUNKS_DIR = os.path.join(DOWNLOADS_DIR, "chunks")
CLIPS_DIR = os.path.join(DOWNLOADS_DIR, "clips")
MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")

# Ensure directories exist
for dir_path in [DOWNLOADS_DIR, CHUNKS_DIR, CLIPS_DIR, MODELS_DIR]:
    os.makedirs(dir_path, exist_ok=True)

# Video processing settings
CHUNK_LENGTH = 30  # seconds
CLIP_DURATION = 15  # seconds (total clip length)
CLIP_BEFORE_EVENT = 5  # seconds before kill event
CLIP_AFTER_EVENT = 10  # seconds after kill event

# FFmpeg settings
FFMPEG_PATH = r"C:\ffmpeg\ffmpeg.exe"

# AI Model settings
DETECTION_MODEL = "yolov8n.pt"  # YOLOv8 nano model (lightweight)
DETECTION_CONFIDENCE_THRESHOLD = 0.5
AUDIO_MODEL = "base"  # faster-whisper model size: tiny, base, small, medium, large
FRAME_SAMPLE_RATE = 5  # Process every 5th frame (for speed)
AUDIO_SAMPLE_RATE = 16000  # Hz

# Kill detection settings
KILL_KEYWORDS = ["kill", "killed", "death", "dead", "eliminated", "destroy"]
MIN_KILL_CONFIDENCE = 0.6  # Minimum confidence score for a detected kill

# Logging
LOG_LEVEL = "INFO"
LOG_FILE = os.path.join(os.path.dirname(__file__), "clipper.log")

# Stream settings
DEFAULT_OBS_PATH = r"C:\Users\info\Videos"
STREAM_TIMEOUT = 3600  # seconds (1 hour max download time)
