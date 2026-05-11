"""Configuration settings for the AI clip maker."""

import os
from dotenv import load_dotenv
load_dotenv()

BUFFER_API_KEY = os.getenv('BUFFER_API_KEY')
BUFFER_YOUTUBE_CHANNEL_ID = os.getenv('BUFFER_YOUTUBE_CHANNEL_ID')
BUFFER_INSTAGRAM_CHANNEL_ID = os.getenv('BUFFER_INSTAGRAM_CHANNEL_ID')
BUFFER_TIKTOK_CHANNEL_ID = os.getenv('BUFFER_TIKTOK_CHANNEL_ID')

CHUNK_LENGTH = 30
# Directory paths
DOWNLOADS_DIR = os.path.join(os.path.dirname(__file__), "downloads")
CHUNKS_DIR = os.path.join(DOWNLOADS_DIR, "chunks")
CLIPS_DIR = os.path.join(DOWNLOADS_DIR, "clips")
MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")

# Ensure directories exist
for dir_path in [DOWNLOADS_DIR, CHUNKS_DIR, CLIPS_DIR, MODELS_DIR]:
    os.makedirs(dir_path, exist_ok=True)

# Video processing settings
CLIP_DURATION = 15  # seconds (total clip length)
CLIP_BEFORE_EVENT = 5  # seconds before kill event
CLIP_AFTER_EVENT = 10  # seconds after kill event
KILL_CLIP_COOLDOWN = 30  # seconds minimum between saving kill clips

# FFmpeg settings
FFMPEG_PATH = r"C:\ffmpeg\ffmpeg.exe"

# Logging
LOG_LEVEL = "INFO"
LOG_FILE = os.path.join(os.path.dirname(__file__), "clipper.log")

# Stream settings
DEFAULT_OBS_PATH = r"C:\Users\info\Videos"
STREAM_TIMEOUT = 3600  # seconds (1 hour max download time)

# AI Model settings
DETECTION_MODEL = "yolov8n.pt"  # YOLO model for object detection
DETECTION_CONFIDENCE_THRESHOLD = 0.5  # Minimum confidence for detections
AUDIO_MODEL = "base"  # Whisper model size for audio transcription

# Frame and audio sampling
FRAME_SAMPLE_RATE = 1  # Process every Nth frame
AUDIO_SAMPLE_RATE = 16000  # Hz for audio processing

# Kill detection settings
KILL_KEYWORDS = ["killed", "eliminated", "downed", "finished", "headshot"]
MIN_KILL_CONFIDENCE = 0.6  # Minimum confidence to report a kill
