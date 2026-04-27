"""
Vertical Video Converter for TikTok/Reels/Shorts (GPU Accelerated)
==================================================================
Converts horizontal gameplay video (16:9) to vertical format (9:16, 1080x1920)
with blurred background, centered main video, and customizable banner overlay.

GPU Acceleration:
- Uses CUDA-accelerated OpenCV operations when available
- Automatically falls back to CPU if CUDA is not available
- Optimized for NVIDIA RTX GPUs (5080, 4090, 4080, etc.)

Features:
- Blurred background from scaled original frame
- Centered sharp main video (~80% height)
- Semi-transparent top banner with neon green text (Kick-style)
- Text glow effect with shadow
- Optional zoom-in effect over time
- Optional brightness/contrast enhancement
- Preserves original FPS
- Handles various input resolutions
- Support for custom TTF fonts via Pillow (optional)

Usage:
    python vertical_video_converter.py --input video.mp4 --output vertical.mp4
    python vertical_video_converter.py --input video.mp4 --output vertical.mp4 --zoom --enhance
    python vertical_video_converter.py --input video.mp4 --output vertical.mp4 --gpu  # Force GPU

Author: AI Assistant
"""

import subprocess

import cv2
import numpy as np
import argparse
import sys
from pathlib import Path
from typing import Tuple, Optional
import time

# Try to import PIL for custom font support
try:
    from PIL import Image, ImageDraw, ImageFont
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# Check for CUDA support in OpenCV
CUDA_AVAILABLE = cv2.cuda.getCudaEnabledDeviceCount() > 0
if CUDA_AVAILABLE:
    print(f"[OK] CUDA available: {cv2.cuda.getCudaEnabledDeviceCount()} GPU(s) detected")
    print(f"     Using GPU: {cv2.cudaDeviceInfo()}")
else:
    print("[i] CUDA not available - using CPU processing")


class GPUAcceleratedConverter:
    """GPU-accelerated video converter using CUDA."""

    def __init__(self, kernel_size: Tuple[int, int]):
        self.kernel_size = kernel_size

    def create_blurred_background_gpu(self, frame: np.ndarray, output_size: Tuple[int, int]) -> np.ndarray:
        """Create blurred background using GPU acceleration."""
        h, w = frame.shape[:2]
        out_w, out_h = output_size

        # Upload to GPU
        gpu_frame = cv2.cuda_GpuMat()
        gpu_frame.upload(frame)

        # Calculate scale to cover entire output
        scale = max(out_w / w, out_h / h)
        new_w = int(w * scale)
        new_h = int(h * scale)

        # Resize on GPU
        gpu_resized = cv2.cuda.resize(gpu_frame, (new_w, new_h), interpolation=cv2.INTER_CUBIC)

        # Center crop on GPU
        x_start = max(0, (new_w - out_w) // 2)
        y_start = max(0, (new_h - out_h) // 2)
        gpu_cropped = gpu_resized_roi = gpu_resized.submat(y_start, y_start + out_h, x_start, x_start + out_w)

        # Download to CPU for blur (CPU blur is often faster for large kernels)
        cropped = gpu_cropped.download()

        # Apply Gaussian blur on CPU (large kernel blur is efficient on CPU)
        blurred = cv2.GaussianBlur(cropped, self.kernel_size, 0)

        return blurred

    def resize_gpu(self, frame: np.ndarray, size: Tuple[int, int]) -> np.ndarray:
        """Resize frame using GPU acceleration."""
        gpu_frame = cv2.cuda_GpuMat()
        gpu_frame.upload(frame)

        gpu_resized = cv2.cuda.resize(gpu_frame, size, interpolation=cv2.INTER_CUBIC)
        return gpu_resized.download()

    def apply_enhancement_gpu(self, frame: np.ndarray, brightness: float, contrast: float) -> np.ndarray:
        """Apply brightness and contrast enhancement using GPU."""
        gpu_frame = cv2.cuda_GpuMat()
        gpu_frame.upload(frame)

        # Convert to float for calculation
        gpu_float = cv2.cuda.divide(gpu_frame, cv2.cuda_GpuMat(frame.shape, cv2.CV_8U, 255.0))

        # Apply contrast and brightness
        gpu_enhanced = cv2.cuda.multiply(gpu_float, cv2.cuda_GpuMat(frame.shape, cv2.CV_32F, contrast))
        gpu_enhanced = cv2.cuda.add(gpu_enhanced, cv2.cuda_GpuMat(frame.shape, cv2.CV_32F, (brightness - 1) * 127.5))

        # Clip and convert back
        gpu_clipped = cv2.cuda.multiply(gpu_enhanced, cv2.cuda_GpuMat(frame.shape, cv2.CV_32F, 1.0), dtype=cv2.CV_8U)

        return gpu_clipped.download()


class VerticalVideoConverter:
    """
    A class to convert horizontal videos to vertical 9:16 format
    suitable for TikTok, Instagram Reels, and YouTube Shorts.
    """

    # Default configuration with Kick-style settings
    DEFAULT_CONFIG = {
        "output": {"width": 1080, "height": 1920},
        "main_video": {"height_ratio": 0.80, "max_width_ratio": 1},
        "banner": {
            "height": 150,
            "color": [0, 0, 0],
            "alpha": 0.6,
            "position": "top",        # "top", "bottom", or custom y-offset
            "y_offset": 200             # Custom vertical offset (pixels from position)
        },
        "text": {
            "content": "kick.com/bitspecter",
            "color": [80, 255, 120],  # Softer neon green (Kick vibe)
            "font": "HERSHEY_DUPLEX",  # Better than SIMPLEX for OpenCV
            "scale": 1.5,
            "thickness": 1,
            "glow_iterations": 1,
            "glow_colors": [
                [0, 255, 120],    # Outer glow
                [50, 255, 150],   # Mid glow
                [120, 255, 180]   # Inner glow
            ],
            "shadow_color": [0, 0, 0],
            "shadow_offset": 2,
            "ttf_font": None,     # Path to custom TTF font (e.g., Montserrat-Bold.ttf)
            "ttf_size": 48,       # TTF font size
            "y_offset": 0,        # Additional vertical offset for text within banner
            "horizontal_align": "center"  # "left", "center", "right"
        },
        "blur": {"kernel_size": 99},
        "enhancement": {"brightness_factor": 1.1, "contrast_factor": 1.15},
        "zoom": {"enabled": False, "start_scale": 1.0, "end_scale": 1.15},
        "codec": {"preferred": ["mp4v", "avc1", "X264", "XVID"]}
    }

    # Font mapping for OpenCV Hershey fonts
    FONT_MAP = {
        "HERSHEY_SIMPLEX": cv2.FONT_HERSHEY_SIMPLEX,
        "HERSHEY_PLAIN": cv2.FONT_HERSHEY_PLAIN,
        "HERSHEY_DUPLEX": cv2.FONT_HERSHEY_DUPLEX,
        "HERSHEY_COMPLEX": cv2.FONT_HERSHEY_COMPLEX,
        "HERSHEY_TRIPLEX": cv2.FONT_HERSHEY_TRIPLEX,
        "HERSHEY_SCRIPT_SIMPLEX": cv2.FONT_HERSHEY_SCRIPT_SIMPLEX,
        "HERSHEY_SCRIPT_COMPLEX": cv2.FONT_HERSHEY_SCRIPT_COMPLEX,
    }

    def __init__(
        self,
        enable_zoom: Optional[bool] = None,
        enable_enhancement: Optional[bool] = None,
        banner_text: Optional[str] = None,
        blur_strength: Optional[int] = None,
        ttf_font: Optional[str] = None,
        use_gpu: Optional[bool] = None
    ):
        """
        Initialize the converter with configuration options.

        Args:
            enable_zoom: Whether to apply gradual zoom-in effect
            enable_enhancement: Whether to apply brightness/contrast enhancement
            banner_text: Text to display in the top banner
            blur_strength: Strength of the background blur (must be odd)
            ttf_font: Path to custom TTF font file (requires Pillow)
            use_gpu: Whether to use GPU acceleration (auto-detected if None)
        """
        # Load defaults
        config = self.DEFAULT_CONFIG

        # Extract settings from config
        output_cfg = config.get("output", {})
        self.OUTPUT_WIDTH = output_cfg.get("width", 1080)
        self.OUTPUT_HEIGHT = output_cfg.get("height", 1920)

        main_video_cfg = config.get("main_video", {})
        self.MAIN_VIDEO_HEIGHT_RATIO = main_video_cfg.get("height_ratio", 0.80)
        self.MAX_WIDTH_RATIO = main_video_cfg.get("max_width_ratio", 1)

        banner_cfg = config.get("banner", {})
        self.BANNER_HEIGHT = banner_cfg.get("height", 150)
        banner_color = banner_cfg.get("color", [0, 0, 0])
        self.BANNER_COLOR = tuple(banner_color)
        self.BANNER_ALPHA = banner_cfg.get("alpha", 0.6)
        self.BANNER_POSITION = banner_cfg.get("position", "top")  # "top", "bottom", or int
        self.BANNER_Y_OFFSET = banner_cfg.get("y_offset", 0)

        text_cfg = config.get("text", {})
        self.TEXT_CONTENT = text_cfg.get("content", "kick.com/bitspecter")
        text_color = text_cfg.get("color", [80, 255, 120])
        self.TEXT_COLOR = tuple(text_color)
        font_name = text_cfg.get("font", "HERSHEY_DUPLEX")
        self.TEXT_FONT = self.FONT_MAP.get(font_name, cv2.FONT_HERSHEY_DUPLEX)
        self.TEXT_SCALE = text_cfg.get("scale", 1.5)
        self.TEXT_THICKNESS = text_cfg.get("thickness", 3)
        self.GLOW_ITERATIONS = text_cfg.get("glow_iterations", 3)
        self.TEXT_Y_OFFSET = text_cfg.get("y_offset", 0)
        self.TEXT_HORIZ_ALIGN = text_cfg.get("horizontal_align", "center")  # "left", "center", "right"

        # Glow colors for Kick-style effect
        glow_colors_cfg = text_cfg.get("glow_colors", [
            [0, 255, 120], [50, 255, 150], [120, 255, 180]
        ])
        self.GLOW_COLORS = [tuple(c) for c in glow_colors_cfg]

        # Shadow settings
        shadow_color_cfg = text_cfg.get("shadow_color", [0, 0, 0])
        self.SHADOW_COLOR = tuple(shadow_color_cfg)
        self.SHADOW_OFFSET = text_cfg.get("shadow_offset", 2)

        # TTF font settings (for PIL)
        self.TTF_FONT_PATH = ttf_font if ttf_font else text_cfg.get("ttf_font", None)
        self.TTF_FONT_SIZE = text_cfg.get("ttf_size", 48)
        self.USE_TTF = self.TTF_FONT_PATH is not None and PIL_AVAILABLE

        blur_cfg = config.get("blur", {})
        self.BLUR_KERNEL_SIZE_DEFAULT = blur_cfg.get("kernel_size", 99)

        enhancement_cfg = config.get("enhancement", {})
        self.BRIGHTNESS_FACTOR = enhancement_cfg.get("brightness_factor", 1.1)
        self.CONTRAST_FACTOR = enhancement_cfg.get("contrast_factor", 1.15)

        zoom_cfg = config.get("zoom", {})
        self.ZOOM_ENABLED_DEFAULT = zoom_cfg.get("enabled", False)
        self.ZOOM_START_SCALE = zoom_cfg.get("start_scale", 1.0)
        self.ZOOM_END_SCALE = zoom_cfg.get("end_scale", 1.15)

        codec_cfg = config.get("codec", {})
        self.CODEC_PREFERRED = codec_cfg.get("preferred", ["mp4v", "avc1", "X264", "XVID"])

        # Apply command-line overrides
        self.enable_zoom = enable_zoom if enable_zoom is not None else self.ZOOM_ENABLED_DEFAULT
        self.enable_enhancement = enable_enhancement if enable_enhancement is not None else False
        self.banner_text = banner_text if banner_text is not None else self.TEXT_CONTENT
        blur_strength = blur_strength if blur_strength is not None else self.BLUR_KERNEL_SIZE_DEFAULT

        # GPU settings
        self.use_gpu = use_gpu if use_gpu is not None else CUDA_AVAILABLE

        # Ensure blur kernel size is odd
        if blur_strength % 2 == 0:
            blur_strength += 1
        self.blur_kernel_size = (blur_strength, blur_strength)

        # Initialize GPU accelerator if available and enabled
        self.gpu_converter = None
        if self.use_gpu and CUDA_AVAILABLE:
            self.gpu_converter = GPUAcceleratedConverter(self.blur_kernel_size)
            print("[OK] GPU acceleration enabled")

        # State variables
        self.total_frames = 0
        self.current_frame = 0

    def create_blurred_background(
        self,
        frame: np.ndarray,
        output_size: Optional[Tuple[int, int]] = None
    ) -> np.ndarray:
        """Create a blurred background by scaling the frame to fill the output size."""
        if output_size is None:
            output_size = (self.OUTPUT_WIDTH, self.OUTPUT_HEIGHT)

        if self.gpu_converter:
            return self.gpu_converter.create_blurred_background_gpu(frame, output_size)

        # CPU implementation
        h, w = frame.shape[:2]
        out_w, out_h = output_size

        # Calculate scale to cover entire output
        scale = max(out_w / w, out_h / h)
        new_w = int(w * scale)
        new_h = int(h * scale)

        # Resize and crop to center
        resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_CUBIC)

        # Center crop
        x_start = max(0, (new_w - out_w) // 2)
        y_start = max(0, (new_h - out_h) // 2)
        cropped = resized[y_start:y_start + out_h, x_start:x_start + out_w]

        # Apply Gaussian blur
        blurred = cv2.GaussianBlur(cropped, self.blur_kernel_size, 0)

        return blurred

    def apply_zoom_effect(
        self,
        frame: np.ndarray,
        frame_index: int,
        total_frames: int
    ) -> np.ndarray:
        """Apply a gradual zoom-in effect over the video duration."""
        if not self.enable_zoom or total_frames == 0:
            return frame

        # Calculate progress (0.0 to 1.0)
        progress = frame_index / total_frames

        # Calculate current zoom scale with smooth easing
        smooth_progress = progress * progress * (3 - 2 * progress)
        current_scale = self.ZOOM_START_SCALE + (self.ZOOM_END_SCALE - self.ZOOM_START_SCALE) * smooth_progress

        h, w = frame.shape[:2]
        center_x, center_y = w // 2, h // 2

        # Calculate new dimensions
        new_w = int(w / current_scale)
        new_h = int(h / current_scale)

        # Calculate crop coordinates
        x_start = center_x - new_w // 2
        y_start = center_y - new_h // 2

        # Ensure we don't go out of bounds
        x_start = max(0, min(x_start, w - new_w))
        y_start = max(0, min(y_start, h - new_h))

        # Crop and resize back to original size
        cropped = frame[y_start:y_start + new_h, x_start:x_start + new_w]
        zoomed = cv2.resize(cropped, (w, h), interpolation=cv2.INTER_CUBIC)

        return zoomed

    def apply_enhancement(self, frame: np.ndarray) -> np.ndarray:
        """Apply brightness and contrast enhancement to make the video pop."""
        if not self.enable_enhancement:
            return frame

        if self.gpu_converter:
            return self.gpu_converter.apply_enhancement_gpu(
                frame, self.BRIGHTNESS_FACTOR, self.CONTRAST_FACTOR
            )

        # CPU implementation
        # Convert to float for calculation
        enhanced = frame.astype(np.float32)

        # Apply brightness and contrast
        enhanced = enhanced * self.CONTRAST_FACTOR + (self.BRIGHTNESS_FACTOR - 1) * 127.5

        # Clip to valid range and convert back
        enhanced = np.clip(enhanced, 0, 255).astype(np.uint8)

        return enhanced

    def add_banner_with_glow(
        self,
        frame: np.ndarray,
        text: str
    ) -> np.ndarray:
        """Add a semi-transparent banner with glowing text at configured position."""
        # Create a copy for the overlay
        output = frame.copy()

        # Calculate banner Y position based on configuration
        if self.BANNER_POSITION == "top":
            banner_y_start = self.BANNER_Y_OFFSET
            banner_y_end = banner_y_start + self.BANNER_HEIGHT
        elif self.BANNER_POSITION == "bottom":
            banner_y_end = self.OUTPUT_HEIGHT - self.BANNER_Y_OFFSET
            banner_y_start = banner_y_end - self.BANNER_HEIGHT
        elif isinstance(self.BANNER_POSITION, int):
            # Custom Y position (center the banner on this Y coordinate)
            banner_y_start = self.BANNER_POSITION - self.BANNER_HEIGHT // 2 + self.BANNER_Y_OFFSET
            banner_y_end = banner_y_start + self.BANNER_HEIGHT
        else:
            # Default to top
            banner_y_start = self.BANNER_Y_OFFSET
            banner_y_end = banner_y_start + self.BANNER_HEIGHT

        # Ensure banner is within frame bounds
        banner_y_start = max(0, banner_y_start)
        banner_y_end = min(self.OUTPUT_HEIGHT, banner_y_end)

        # Create banner region (semi-transparent black rectangle)
        banner_h = banner_y_end - banner_y_start
        if banner_h <= 0:
            return output

        banner_overlay = np.zeros((banner_h, self.OUTPUT_WIDTH, 3), dtype=np.uint8)
        banner_overlay[:] = self.BANNER_COLOR

        # Blend banner with frame
        roi = output[banner_y_start:banner_y_end, :]
        cv2.addWeighted(banner_overlay, self.BANNER_ALPHA, roi, 1 - self.BANNER_ALPHA, 0, roi)

        # Use TTF font via PIL if available, otherwise use OpenCV
        if self.USE_TTF:
            return self._add_banner_with_glow_pil(output, text, banner_y_start, banner_y_end)
        else:
            return self._add_banner_with_glow_opencv(output, text, banner_y_start, banner_y_end)

    def _add_banner_with_glow_opencv(
        self,
        output: np.ndarray,
        text: str,
        banner_y_start: int,
        banner_y_end: int
    ) -> np.ndarray:
        """Add banner text using OpenCV Hershey fonts."""
        banner_height = banner_y_end - banner_y_start

        # Calculate text size
        (text_width, text_height), baseline = cv2.getTextSize(
            text, self.TEXT_FONT, self.TEXT_SCALE, self.TEXT_THICKNESS
        )

        # Calculate horizontal position based on alignment
        if self.TEXT_HORIZ_ALIGN == "left":
            text_x = 20  # 20px from left edge
        elif self.TEXT_HORIZ_ALIGN == "right":
            text_x = self.OUTPUT_WIDTH - text_width - 20  # 20px from right edge
        else:  # center
            text_x = (self.OUTPUT_WIDTH - text_width) // 2

        # Calculate vertical position (centered in banner + offset)
        text_y = banner_y_start + (banner_height + text_height) // 2 + self.TEXT_Y_OFFSET

        # Step 1: Draw shadow (offset for depth)
        if self.SHADOW_OFFSET > 0:
            cv2.putText(
                output, text, (text_x + self.SHADOW_OFFSET, text_y + self.SHADOW_OFFSET),
                self.TEXT_FONT, self.TEXT_SCALE, self.SHADOW_COLOR, self.TEXT_THICKNESS + 2
            )

        # Step 2: Draw glow layers (multiple layers with increasing thickness)
        for i, glow_color in enumerate(self.GLOW_COLORS):
            glow_thickness = self.TEXT_THICKNESS + (len(self.GLOW_COLORS) - i) * 2
            cv2.putText(
                output, text, (text_x, text_y),
                self.TEXT_FONT, self.TEXT_SCALE, glow_color, glow_thickness
            )

        # Step 3: Draw main text (sharp, bright neon green)
        cv2.putText(
            output, text, (text_x, text_y),
            self.TEXT_FONT, self.TEXT_SCALE, self.TEXT_COLOR, self.TEXT_THICKNESS
        )

        return output

    def _add_banner_with_glow_pil(
        self,
        output: np.ndarray,
        text: str,
        banner_y_start: int,
        banner_y_end: int
    ) -> np.ndarray:
        """Add banner text using PIL with custom TTF font for better quality."""
        banner_height = banner_y_end - banner_y_start

        # Convert BGR to RGB for PIL
        rgb_frame = cv2.cvtColor(output, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(rgb_frame)
        draw = ImageDraw.Draw(pil_image)

        # Load TTF font
        try:
            font = ImageFont.truetype(self.TTF_FONT_PATH, self.TTF_FONT_SIZE)
        except Exception as e:
            print(f"Warning: Could not load TTF font: {e}. Falling back to OpenCV.")
            return self._add_banner_with_glow_opencv(output, text, banner_y_start, banner_y_end)

        # Calculate text size
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]

        # Calculate horizontal position based on alignment
        if self.TEXT_HORIZ_ALIGN == "left":
            text_x = 20  # 20px from left edge
        elif self.TEXT_HORIZ_ALIGN == "right":
            text_x = self.OUTPUT_WIDTH - text_width - 20  # 20px from right edge
        else:  # center
            text_x = (self.OUTPUT_WIDTH - text_width) // 2

        # Calculate vertical position (centered in banner + offset)
        text_y = banner_y_start + (banner_height + text_height) // 2 - bbox[1] + self.TEXT_Y_OFFSET

        # Step 1: Draw shadow (offset for depth)
        if self.SHADOW_OFFSET > 0:
            draw.text(
                (text_x + self.SHADOW_OFFSET, text_y + self.SHADOW_OFFSET),
                text, font=font, fill=tuple(reversed(self.SHADOW_COLOR))
            )

        # Step 2: Draw glow layers (multiple layers with increasing size)
        for i, glow_color in enumerate(self.GLOW_COLORS):
            glow_size = self.TTF_FONT_SIZE + (len(self.GLOW_COLORS) - i) * 4
            try:
                glow_font = ImageFont.truetype(self.TTF_FONT_PATH, glow_size)
            except:
                glow_font = font
            draw.text(
                (text_x, text_y), text, font=glow_font,
                fill=tuple(reversed(glow_color))
            )

        # Step 3: Draw main text (sharp, bright neon green)
        draw.text(
            (text_x, text_y), text, font=font,
            fill=tuple(reversed(self.TEXT_COLOR))
        )

        # Convert back to BGR for OpenCV
        output = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)

        return output

    def create_main_video_overlay(
        self,
        frame: np.ndarray,
        original_width: int,
        original_height: int
    ) -> np.ndarray:
        """Create the centered main video overlay, constrained to fit within output bounds."""
        # Target height is 80% of output height
        target_height = int(self.OUTPUT_HEIGHT * self.MAIN_VIDEO_HEIGHT_RATIO)

        # Calculate scale to fit within target height
        scale_height = target_height / original_height

        # Calculate scale to fit within output width (with some margin)
        max_width = int(self.OUTPUT_WIDTH * self.MAX_WIDTH_RATIO)
        scale_width = max_width / original_width

        # Use the smaller scale to ensure it fits within both constraints
        scale = min(scale_height, scale_width)

        # Calculate new dimensions maintaining aspect ratio
        new_width = int(original_width * scale)
        new_height = int(original_height * scale)

        # Resize frame to new dimensions (GPU accelerated if available)
        if self.gpu_converter:
            return self.gpu_converter.resize_gpu(frame, (new_width, new_height))
        else:
            return cv2.resize(frame, (new_width, new_height), interpolation=cv2.INTER_CUBIC)

    def composite_frame(
        self,
        frame: np.ndarray,
        original_width: int,
        original_height: int,
        frame_index: int,
        total_frames: int
    ) -> np.ndarray:
        """Composite a single frame into the vertical format."""
        # Step 1: Create blurred background
        background = self.create_blurred_background(frame)

        # Step 2: Apply enhancement to main frame (optional)
        enhanced_frame = self.apply_enhancement(frame)

        # Step 3: Apply zoom effect (optional)
        zoomed_frame = self.apply_zoom_effect(enhanced_frame, frame_index, total_frames)

        # Step 4: Create main video overlay
        main_video = self.create_main_video_overlay(
            zoomed_frame, original_width, original_height
        )

        # Step 5: Calculate position to center the main video
        main_h, main_w = main_video.shape[:2]
        x_offset = (self.OUTPUT_WIDTH - main_w) // 2
        y_offset = (self.OUTPUT_HEIGHT - main_h) // 2

        # Step 6: Place main video on background
        output = background.copy()
        output[y_offset:y_offset + main_h, x_offset:x_offset + main_w] = main_video

        # Step 7: Add banner with glow text
        output = self.add_banner_with_glow(output, self.banner_text)

        return output

    def convert(
        self,
        input_path: str,
        output_path: str,
        progress_callback: Optional[callable] = None
    ) -> bool:
        start_time = time.time()

        input_file = Path(input_path)
        if not input_file.exists():
            print(f"Error: Input file '{input_path}' does not exist.")
            return False

        cap = cv2.VideoCapture(str(input_file))
        if not cap.isOpened():
            print(f"Error: Could not open video file '{input_path}'.")
            return False

        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        original_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        original_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        if fps == 0 or total_frames == 0:
            print("Error: Could not determine video properties.")
            cap.release()
            return False

        print(f"Input: {original_width}x{original_height} @ {fps:.2f} FPS")
        print(f"Output: {self.OUTPUT_WIDTH}x{self.OUTPUT_HEIGHT}")
        print(f"Processing: {'GPU (CUDA)' if self.use_gpu and CUDA_AVAILABLE else 'CPU'}")

        self.total_frames = total_frames

        # 🔥 Choose encoder (GPU if available)
        if self.use_gpu and CUDA_AVAILABLE:
            codec = "h264_nvenc"
            extra = ["-preset", "p5", "-b:v", "6M"]
            print("[OK] Using NVIDIA GPU encoding (NVENC)")
        else:
            codec = "libx264"
            extra = ["-preset", "fast", "-crf", "23"]
            print("[OK] Using CPU encoding (libx264)")

        ffmpeg_cmd = [
            "ffmpeg",
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "bgr24",
            "-s", f"{self.OUTPUT_WIDTH}x{self.OUTPUT_HEIGHT}",
            "-r", str(fps),
            "-i", "-",
            "-c:v", codec,
            *extra,
            "-pix_fmt", "yuv420p",
            output_path
        ]

        process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

        print("Processing frames...", end="", flush=True)

        frame_count = 0
        frame_times = []

        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    break

                if frame is None:
                    continue

                if len(frame.shape) == 2:
                    frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
                elif frame.shape[2] == 4:
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

                frame_start = time.time()

                output_frame = self.composite_frame(
                    frame,
                    original_width,
                    original_height,
                    frame_count,
                    total_frames
                )

                frame_times.append(time.time() - frame_start)

                # 🔥 Send frame to FFmpeg
                process.stdin.write(output_frame.tobytes())

                frame_count += 1

                if frame_count % 30 == 0 or frame_count == total_frames:
                    percentage = (frame_count / total_frames) * 100
                    elapsed = time.time() - start_time
                    avg_fps = frame_count / elapsed if elapsed > 0 else 0

                    print(f"\r{frame_count}/{total_frames} ({percentage:.1f}%) | {avg_fps:.1f} FPS", end="", flush=True)

                    if progress_callback:
                        progress_callback(frame_count, total_frames, percentage)

        except Exception as e:
            print(f"\nError: {e}")
            cap.release()
            process.stdin.close()
            process.wait()
            return False

        cap.release()
        process.stdin.close()
        process.wait()

        elapsed = time.time() - start_time
        avg_fps = frame_count / elapsed if elapsed > 0 else 0

        print("\n\n✅ Done!")
        print(f"Frames: {frame_count}")
        print(f"Time: {elapsed:.1f}s")
        print(f"Speed: {avg_fps:.1f} FPS")
        print(f"Saved: {output_path}")

        return True


def main():
    """Main function with command-line argument parsing."""
    parser = argparse.ArgumentParser(
        description="Convert horizontal video to vertical 9:16 format for TikTok/Reels/Shorts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --input video.mp4 --output vertical.mp4
  %(prog)s --input gameplay.mp4 --output tiktok.mp4 --zoom --enhance
  %(prog)s --input video.mp4 --output vertical.mp4 --text "twitch.tv/mystream"
  %(prog)s --input video.mp4 --output vertical.mp4 --blur 121
  %(prog)s --input video.mp4 --output vertical.mp4 --ttf "C:/Windows/Fonts/arial.ttf"
  %(prog)s --input video.mp4 --output vertical.mp4 --gpu  # Force GPU acceleration
        """
    )

    parser.add_argument(
        '--input', '-i',
        required=True,
        help='Path to input video file'
    )

    parser.add_argument(
        '--output', '-o',
        required=True,
        help='Path to output video file'
    )

    parser.add_argument(
        '--zoom', '-z',
        action='store_true',
        help='Enable gradual zoom-in effect'
    )

    parser.add_argument(
        '--enhance', '-e',
        action='store_true',
        help='Enable brightness/contrast enhancement'
    )

    parser.add_argument(
        '--text', '-t',
        default=None,
        help='Text to display in the top banner (default: kick.com/bitspecter)'
    )

    parser.add_argument(
        '--blur', '-b',
        type=int,
        default=None,
        help='Blur kernel size for background (must be odd)'
    )

    parser.add_argument(
        '--ttf',
        type=str,
        default=None,
        help='Path to TTF font file for better text quality (requires Pillow)'
    )

    parser.add_argument(
        '--gpu',
        action='store_true',
        help='Force GPU acceleration (auto-enabled if CUDA available)'
    )

    parser.add_argument(
        '--cpu',
        action='store_true',
        help='Force CPU processing (disable GPU)'
    )

    args = parser.parse_args()

    # Determine blur strength (None means use default)
    blur_strength = args.blur if args.blur is not None else None

    # Determine GPU usage
    use_gpu = None
    if args.gpu:
        use_gpu = True
    elif args.cpu:
        use_gpu = False

    # Create converter instance
    converter = VerticalVideoConverter(
        enable_zoom=args.zoom,
        enable_enhancement=args.enhance,
        banner_text=args.text,
        blur_strength=blur_strength,
        ttf_font=args.ttf,
        use_gpu=use_gpu
    )

    # Convert video
    success = converter.convert(args.input, args.output)

    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()