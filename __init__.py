"""Clipper package initialization."""

__version__ = "1.0.0"
__author__ = "AI Clip Maker"
__description__ = "AI-powered kill detection and clip extraction from Twitch streams"

from config import (
    DOWNLOADS_DIR,
    CLIPS_DIR,
    CHUNKS_DIR,
    CLIP_DURATION,
    CLIP_BEFORE_EVENT,
    CLIP_AFTER_EVENT,
)

__all__ = [
    "DOWNLOADS_DIR",
    "CLIPS_DIR",
    "CHUNKS_DIR",
    "CLIP_DURATION",
    "CLIP_BEFORE_EVENT",
    "CLIP_AFTER_EVENT",
]
