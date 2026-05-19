"""OCR Configuration Settings for Full-Screen Kill Detection"""

import os
import json

# Load unified config from JSON file
CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'clipper_config.json')

with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
    CONFIG = json.load(f)

# ==============================================================================
# OCR BACKEND SELECTION
# ==============================================================================
OCR_BACKEND = CONFIG['ocr']['backend']
OCR_USE_GPU = CONFIG['ocr']['useGpu']
OCR_LANGUAGES = ['en']
OCR_CONFIDENCE_MIN = CONFIG['ocr']['confidenceThreshold']
MIN_SCORE = CONFIG['ocr']['minKillScore']

# ==============================================================================
# KILL DETECTION SETTINGS
# ==============================================================================
SEQUENCE_PATTERNS = CONFIG['sequencePatterns']
DETECTION_ZONES = CONFIG['detectionZones']
MIN_KILL_SCORE = CONFIG['ocr']['minKillScore']
TIME_BEFORE_FIRST_DETECTION = CONFIG['ocr']['timeBeforeKill']
TIME_AFTER_LAST_DETECTION = CONFIG['ocr']['timeAfterKill']
DETECTION_FPS = CONFIG['ocr']['detectionFps']
FRAME_BATCH = CONFIG['ocr']['frameBatch']
START_FRAME = CONFIG['ocr']['startFrame']
END_FRAME = CONFIG['ocr']['endFrame']
TEXT_LEAD_IN = 2.0
# ==============================================================================
# PREPROCESSING SETTINGS
# ==============================================================================
PREPROCESS_ADAPTIVE_CONTRAST = True
CLAHE_CLIP_LIMIT = 2.0
CLAHE_TILE_GRID = (8, 8)

# ==============================================================================
# REGION SCANNING SETTINGS
# ==============================================================================

# Killfeed region coordinates from config
KILLFEED_REGION = [
    CONFIG['ocr']['killfeedRegion']['top'],
    CONFIG['ocr']['killfeedRegion']['right'],
    CONFIG['ocr']['killfeedRegion']['bottom'],
    CONFIG['ocr']['killfeedRegion']['left']
]

# ==============================================================================
# CLIP EXTRACTION
# ==============================================================================
CLIP_BEFORE_KILL = CONFIG['ocr']['preKillBuffer']
CLIP_AFTER_KILL = CONFIG['ocr']['postKillBuffer']
CLIP_DURATION = 15

# ==============================================================================
# DEBUG & LOGGING
# ==============================================================================
DEBUG_SAVE_FRAMES = CONFIG['ocr']['debugMode']
DEBUG_FRAMES_DIR = os.path.join(os.path.dirname(__file__), "debug_ocr")
DEBUG_VERBOSE_OCR = False
DEBUG_LOG_ALL_TEXT = False

OCR_LOG_LEVEL = "INFO"
LOG_FREQUENCY = 100

# ==============================================================================
# PERFORMANCE
# ==============================================================================
PERF_BATCH_OCR = True
PERF_CACHE_FRAMES = False
PERF_GPU_MEMORY_FRACTION = float(CONFIG['ocr'].get('gpuMemoryFraction', 0.95))
PERF_OCR_VARIANTS = CONFIG['ocr'].get('perfOcrVariants', ['original_gray', 'adaptive_binary'])
PERF_MAX_SCAN_ZONES = int(CONFIG['ocr'].get('maxScanZones', 2))
PERF_MAX_SCAN_WIDTH = int(CONFIG['ocr'].get('maxScanWidth', 1280))
PERF_LOG_TIMING = False