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

"""
import ffmpeg
import cv2
import numpy as np
import argparse
import sys
from pathlib import Path
from typing import Tuple, Optional
import time
import json
import tempfile
import shutil
import os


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


class OverlayRenderer:
    def __init__(self,
        overlay: Optional[str] = None,
        position_x: Optional[int] = 150,
        position_y: Optional[int] = 200,
        height: Optional[int] = 500,
        width: Optional[int] = 800,
        position: Optional[str] = "top",):

        self.OVERLAY_HEIGHT = height
        self.OVERLAY_WIDTH = width
        self.ALPHA = 0.6
        self.POSITION = position  # "top", "bottom", or int
        # Banner image config
        self.OVERLAY_PATH = overlay or "banners/kick.png"
        self.OVERLAY_Y = position_y
        self.OVERLAY_X = position_x

    def add_overlay(
        self,
        frame: np.ndarray
    ) -> np.ndarray:
        """Overlay a banner image at the configured position, size, and y offset."""
        output = frame.copy()
        try:
            banner_img = cv2.imread(self.OVERLAY_PATH, cv2.IMREAD_UNCHANGED)
            if banner_img is None:
                print(f"[WARN] Banner image '{self.OVERLAY_PATH}' not found. Skipping banner overlay.")
                return output
            # Resize banner to config size
            banner_h = self.OVERLAY_HEIGHT
            banner_w = self.OVERLAY_WIDTH
            banner_img = cv2.resize(banner_img, (banner_w, banner_h), interpolation=cv2.INTER_AREA)
            # Determine y position based on config
            if self.OVERLAY_Y is not None:
                y = int(self.OVERLAY_Y)
            else:
                if self.OVERLAY_POSITION == "top":
                    y = 0
                elif self.OVERLAY_POSITION == "bottom":
                    y = self.OUTPUT_HEIGHT - banner_h
                elif isinstance(self.OVERLAY_POSITION, int):
                    y = self.OVERLAY_POSITION
                else:
                    y = 0
            # Determine x position based on config
            if self.OVERLAY_X is not None:
                x = int(self.OVERLAY_X)
            else:
                x = 0
            # Bounds check
            y = max(0, min(self.OUTPUT_HEIGHT - banner_h, y))
            x = max(0, min(self.OUTPUT_WIDTH - banner_w, x))
            # If PNG with alpha, blend; else, paste
            if banner_img.shape[2] == 4:
                alpha = banner_img[:, :, 3] / 255.0
                for c in range(3):
                    output[y:y+banner_h, x:x+banner_w, c] = (
                        alpha * banner_img[:, :, c] + (1 - alpha) * output[y:y+banner_h, x:x+banner_w, c]
                    )
            else:
                output[y:y+banner_h, x:x+banner_w] = banner_img
        except Exception as e:
            print(f"[ERROR] Failed to overlay banner image: {e}")
        return output


class VerticalVideoConverter(
    OverlayRenderer
):
    """
    A class to convert horizontal videos to vertical 9:16 format
    suitable for TikTok, Instagram Reels, and YouTube Shorts.
    """

    # Default configuration with Kick-style settings
    DEFAULT_CONFIG = {
        "output": {"width": 1080, "height": 1920},
        "main_video": {"height_ratio": 0.80, "max_width_ratio": 1},
        "blur": {"kernel_size": 100},
        "enhancement": {"brightness_factor": 1.1, "contrast_factor": 1.15},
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
        enable_enhancement: Optional[bool] = None,
        blur_strength: Optional[int] = None,
        use_gpu: Optional[bool] = None,
        overlay: Optional[str] = None
    ):
        """
        Initialize the converter with configuration options.

        Args:
            enable_enhancement: Whether to apply brightness/contrast enhancement
            blur_strength: Strength of the background blur (must be odd)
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



        blur_cfg = config.get("blur", {})
        self.BLUR_KERNEL_SIZE_DEFAULT = blur_cfg.get("kernel_size", 99)

        enhancement_cfg = config.get("enhancement", {})
        self.BRIGHTNESS_FACTOR = enhancement_cfg.get("brightness_factor", 1.1)
        self.CONTRAST_FACTOR = enhancement_cfg.get("contrast_factor", 1.15)

        codec_cfg = config.get("codec", {})
        self.CODEC_PREFERRED = codec_cfg.get("preferred", ["mp4v", "avc1", "X264", "XVID"])

        # Apply command-line overrides
        self.enable_enhancement = enable_enhancement if enable_enhancement is not None else False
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
        super().__init__(overlay=overlay)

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

    def apply_vertical_transform(
        self,
        video_stream: ffmpeg.nodes.FilterableStream,
    ) -> ffmpeg.nodes.FilterableStream:
        """
        Accepts an ffmpeg video stream and returns a processed vertical stream
        using pure FFmpeg filters (Blur, Scale, Overlay).
        """
        # Split the stream because it's used for background and foreground
        split = video_stream.filter_multi_output('split')
        bg_stream = split[0]
        fg_stream = split[1]

        # 1. Background (blurred)
        bg = (
            bg_stream
            .filter('scale', self.OUTPUT_WIDTH, self.OUTPUT_HEIGHT, force_original_aspect_ratio='increase')
            .filter('crop', self.OUTPUT_WIDTH, self.OUTPUT_HEIGHT)
            .filter('boxblur', luma_radius=self.blur_kernel_size[0]//2, luma_power=2)
        )

        # 2. Main Video (centered - fits width)
        # We scale to fit the output width while maintaining aspect ratio
        main_v = (
            fg_stream
            .filter('scale', self.OUTPUT_WIDTH, -1)
        )

        # 3. Enhancement
        if self.enable_enhancement:
            # eq filter: brightness -1.0 to 1.0 (default 0), contrast 0.0 to 10.0 (default 1)
            main_v = main_v.filter('eq', brightness=self.BRIGHTNESS_FACTOR - 1.0, contrast=self.CONTRAST_FACTOR)

        # 4. Composite: Place main video on background
        # (W-w)/2, (H-h)/2 centers it
        combined = ffmpeg.overlay(bg, main_v, x='(W-w)/2', y='(H-h)/2')

        # 5. Banner Overlay
        banner = ffmpeg.input(self.OVERLAY_PATH)
        banner = banner.filter('scale', self.OVERLAY_WIDTH, self.OVERLAY_HEIGHT)
        
        # Determine position
        x_pos = self.OVERLAY_X if self.OVERLAY_X is not None else 0
        y_pos = self.OVERLAY_Y if self.OVERLAY_Y is not None else 0
        
        final = ffmpeg.overlay(combined, banner, x=x_pos, y=y_pos)

        return final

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

        # Check if video has audio
        has_audio_stream = self.has_audio(input_path)
        if has_audio_stream:
            print("[OK] Audio stream detected - will preserve audio")
        else:
            print("[i] No audio stream detected")

        print(f"Input: {original_width}x{original_height} @ {fps:.2f} FPS")
        print(f"Output: {self.OUTPUT_WIDTH}x{self.OUTPUT_HEIGHT}")
        print(f"Processing: {'GPU (CUDA)' if self.use_gpu and CUDA_AVAILABLE else 'CPU'}")

        self.total_frames = total_frames

        try:
            # 🔥 Choose encoder (GPU if available)
            if self.use_gpu and CUDA_AVAILABLE:
                codec = "h264_nvenc"
                v_params = {"preset": "p5", "b:v": "6M"}
                print("[OK] Using NVIDIA GPU encoding (NVENC)")
            else:
                codec = "libx264"
                v_params = {"preset": "fast", "crf": "23"}
                print("[OK] Using CPU encoding (libx264)")

            # Setup FFmpeg input for piped raw frames
            video_stream = ffmpeg.input(
                'pipe:',
                format='rawvideo',
                pix_fmt='bgr24',
                s=f"{self.OUTPUT_WIDTH}x{self.OUTPUT_HEIGHT}",
                r=str(fps)
            )

            # Setup output with audio from input_path if available
            if has_audio_stream:
                audio_stream = ffmpeg.input(input_path).audio
                output = ffmpeg.output(
                    video_stream,
                    audio_stream,
                    output_path,
                    vcodec=codec,
                    acodec='aac',
                    audio_bitrate='192k',
                    pix_fmt='yuv420p',
                    shortest=None,
                    **v_params
                )
            else:
                output = ffmpeg.output(
                    video_stream,
                    output_path,
                    vcodec=codec,
                    pix_fmt='yuv420p',
                    **v_params
                )

            # Start FFmpeg process
            process = output.overwrite_output().run_async(pipe_stdin=True)

            print("Processing frames...", end="", flush=True)

            frame_count = 0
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

                output_frame = self.composite_frame(
                    frame,
                    original_width,
                    original_height,
                    frame_count,
                    total_frames
                )

                # Write frame to FFmpeg pipe
                process.stdin.write(output_frame.tobytes())

                frame_count += 1

                if frame_count % 30 == 0 or frame_count == total_frames:
                    percentage = (frame_count / total_frames) * 100
                    elapsed = time.time() - start_time
                    avg_fps = frame_count / elapsed if elapsed > 0 else 0
                    print(f"\r{frame_count}/{total_frames} ({percentage:.1f}%) | {avg_fps:.1f} FPS", end="", flush=True)

                    if progress_callback:
                        progress_callback(frame_count, total_frames, percentage)

            cap.release()
            process.stdin.close()
            process.wait()

        except Exception as e:
            print(f"\nError: {e}")
            return False
        finally:
            # cap.release() is called above, but if error happens earlier:
            if cap.isOpened():
                cap.release()

        elapsed = time.time() - start_time
        avg_fps = frame_count / elapsed if elapsed > 0 else 0

        print("\n\n✅ Done!")
        print(f"Frames: {frame_count}")
        print(f"Time: {elapsed:.1f}s")
        print(f"Speed: {avg_fps:.1f} FPS")
        print(f"Saved: {output_path}")

        return output_path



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
        blur_strength=blur_strength,
        use_gpu=use_gpu
    )

    # Convert video
    success = converter.convert(args.input, args.output)

    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()