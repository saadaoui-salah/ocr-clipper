"""AI-based kill detection module for Call of Duty gameplay."""

import os
import cv2
import numpy as np
import logging
from typing import List, Tuple, Dict
from dataclasses import dataclass
import av
from faster_whisper import WhisperModel
from config import (
    DETECTION_MODEL,
    DETECTION_CONFIDENCE_THRESHOLD,
    AUDIO_MODEL,
    FRAME_SAMPLE_RATE,
    AUDIO_SAMPLE_RATE,
    KILL_KEYWORDS,
    MIN_KILL_CONFIDENCE,
    MODELS_DIR,
)

logger = logging.getLogger(__name__)


@dataclass
class KillEvent:
    """Represents a detected kill event."""

    timestamp: float  # seconds from start
    confidence: float  # 0.0 to 1.0
    detection_type: str  # "visual" or "audio"
    details: str  # additional info


class KillDetector:
    """Detects kill events in Call of Duty gameplay using CV and audio analysis."""

    def __init__(self):
        """Initialize the kill detector with AI models."""
        self.yolo_model = None
        self.whisper_model = None
        self._initialize_models()

    def _initialize_models(self):
        """Load YOLO and Whisper models."""
        try:
            # Import ultralytics here to avoid import errors if not strictly needed
            from ultralytics import YOLO

            model_path = os.path.join(MODELS_DIR, DETECTION_MODEL)
            if not os.path.exists(model_path):
                logger.info(f"Downloading YOLO model {DETECTION_MODEL}...")
                self.yolo_model = YOLO(DETECTION_MODEL)
                self.yolo_model.save(model_path)
            else:
                self.yolo_model = YOLO(model_path)
            logger.info(f"YOLO model loaded successfully")
        except Exception as e:
            logger.warning(f"Failed to load YOLO model: {e}. CV detection disabled.")
            self.yolo_model = None

        try:
            self.whisper_model = WhisperModel(AUDIO_MODEL, device="cpu")
            logger.info(f"Whisper model ({AUDIO_MODEL}) loaded successfully")
        except Exception as e:
            logger.warning(f"Failed to load Whisper model: {e}. Audio detection disabled.")
            self.whisper_model = None

    def detect_kills_in_video(self, video_path: str) -> List[KillEvent]:
        """
        Detect all kill events in a video file.

        Args:
            video_path: Path to the video file.

        Returns:
            List of detected KillEvent objects sorted by timestamp.
        """
        logger.info(f"Starting kill detection on {video_path}")
        kill_events = []

        # Detect visual kills (killfeed, screen effects)
        visual_kills = self._detect_visual_kills(video_path)
        kill_events.extend(visual_kills)

        # Detect audio-based kills (game audio, kill announcements)
        audio_kills = self._detect_audio_kills(video_path)
        kill_events.extend(audio_kills)

        # Merge and filter overlapping detections
        kill_events = self._merge_nearby_events(kill_events)

        logger.info(f"Detected {len(kill_events)} kill events")
        return sorted(kill_events, key=lambda k: k.timestamp)

    def _detect_visual_kills(self, video_path: str) -> List[KillEvent]:
        """
        Detect kills using computer vision (killfeed, screen flashes, etc.).

        Args:
            video_path: Path to the video file.

        Returns:
            List of detected visual kill events.
        """
        if not self.yolo_model:
            logger.debug("YOLO model not available, skipping visual detection")
            return []

        visual_kills = []
        try:
            container = av.open(video_path)
            stream = container.streams.video[0]
            fps = float(stream.average_rate)

            frame_count = 0
            for frame in container.decode(stream):
                frame_count += 1

                # Sample frames to reduce processing time
                if frame_count % FRAME_SAMPLE_RATE != 0:
                    continue

                timestamp = frame_count / fps

                # Convert PyAV frame to numpy array for processing
                img_array = frame.to_ndarray(format="bgr24")

                # Run YOLO detection
                # Looking for: red flashes, killfeed text, kill notifications
                results = self.yolo_model(img_array, conf=DETECTION_CONFIDENCE_THRESHOLD, verbose=False)

                # Post-process results
                # In production, you'd train a custom model on CoD UI elements
                # For now, we use general object detection as a proxy
                if len(results) > 0 and len(results[0].boxes) > 0:
                    # Check for high-confidence detections in top-right area (typical killfeed location)
                    for box in results[0].boxes:
                        conf = float(box.conf[0])
                        x1, y1, x2, y2 = box.xyxy[0]
                        # Killfeed is typically in top-right corner
                        img_height, img_width = img_array.shape[:2]
                        if (
                            x2 > img_width * 0.6
                            and y1 < img_height * 0.3
                            and conf > DETECTION_CONFIDENCE_THRESHOLD
                        ):
                            visual_kills.append(
                                KillEvent(
                                    timestamp=timestamp,
                                    confidence=min(conf, 1.0),
                                    detection_type="visual",
                                    details="Potential killfeed or kill indicator detected",
                                )
                            )
                            logger.debug(f"Visual kill detected at {timestamp:.2f}s (conf: {conf:.2f})")

            container.close()
        except Exception as e:
            logger.error(f"Error during visual detection: {e}")

        return visual_kills

    def _detect_audio_kills(self, video_path: str) -> List[KillEvent]:
        """
        Detect kills using audio analysis (game audio, kill announcements).

        Args:
            video_path: Path to the video file.

        Returns:
            List of detected audio kill events.
        """
        if not self.whisper_model:
            logger.debug("Whisper model not available, skipping audio detection")
            return []

        audio_kills = []
        try:
            container = av.open(video_path)
            stream = container.streams.audio[0]

            # Extract audio
            audio_data = []
            for frame in container.decode(stream):
                audio_data.append(frame.to_ndarray())

            if audio_data:
                # Concatenate audio frames
                audio_array = np.concatenate(audio_data, axis=1).astype(np.float32)

                # Resample to model's expected sample rate
                if stream.sample_rate != AUDIO_SAMPLE_RATE:
                    ratio = AUDIO_SAMPLE_RATE / stream.sample_rate
                    audio_array = cv2.resize(
                        audio_array, (int(audio_array.shape[1] * ratio), audio_array.shape[0])
                    )

                # Transcribe audio
                segments, info = self.whisper_model.transcribe(audio_array, language="en")

                # Analyze transcription for kill keywords
                for segment in segments:
                    text = segment.text.lower()
                    for keyword in KILL_KEYWORDS:
                        if keyword in text:
                            confidence = len([k for k in KILL_KEYWORDS if k in text]) / len(
                                KILL_KEYWORDS
                            )
                            audio_kills.append(
                                KillEvent(
                                    timestamp=segment.start,
                                    confidence=min(confidence, 1.0),
                                    detection_type="audio",
                                    details=f"Kill keyword detected: '{text}'",
                                )
                            )
                            logger.debug(
                                f"Audio kill detected at {segment.start:.2f}s: {text[:50]}"
                            )
                            break

            container.close()
        except Exception as e:
            logger.error(f"Error during audio detection: {e}")

        return audio_kills

    def _merge_nearby_events(
        self, events: List[KillEvent], merge_window: float = 2.0
    ) -> List[KillEvent]:
        """
        Merge kill events that occur within a time window (likely same kill event).

        Args:
            events: List of kill events to merge.
            merge_window: Time window in seconds to consider events as the same kill.

        Returns:
            Merged list of kill events.
        """
        if not events:
            return []

        merged = []
        current_group = [events[0]]

        for event in events[1:]:
            if event.timestamp - current_group[-1].timestamp < merge_window:
                current_group.append(event)
            else:
                # Merge current group into single event
                merged_event = self._merge_event_group(current_group)
                merged.append(merged_event)
                current_group = [event]

        # Don't forget the last group
        if current_group:
            merged_event = self._merge_event_group(current_group)
            merged.append(merged_event)

        return merged

    def _merge_event_group(self, events: List[KillEvent]) -> KillEvent:
        """Merge a group of events into a single event."""
        avg_timestamp = np.mean([e.timestamp for e in events])
        max_confidence = max([e.confidence for e in events])
        detection_types = ", ".join(set([e.detection_type for e in events]))
        details = f"Merged {len(events)} detections: {detection_types}"

        return KillEvent(
            timestamp=avg_timestamp,
            confidence=min(max_confidence, 1.0),
            detection_type="merged",
            details=details,
        )
