
import argparse
import logging
import sys
from pathlib import Path
from read_stream import download_stream, get_stream
from split_to_chunks import split_video
from config import LOG_LEVEL, LOG_FILE
from ocr_pipeline import OCRBasedClipExtractor, BatchProcessor
from colorful_logs import setup_colorful_logging, Colors, log_section, log_success, log_error, log_warning, log_info

# Lazy imports for heavy dependencies
KillDetector = None
ClipExtractor = None
import sys
import os

os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# Setup colorful logging for main module
logger = setup_colorful_logging(
    name=__name__,
    level=getattr(logging, LOG_LEVEL),
    log_file=LOG_FILE
)

# Configure root logger to pass through to our setup
root_logger = logging.getLogger()
root_logger.setLevel(getattr(logging, LOG_LEVEL))
# Clear any existing handlers to prevent duplicate output
root_logger.handlers.clear()
# Ensure child module loggers propagate to a shared root handler
for handler in logger.handlers:
    root_logger.addHandler(handler)


def main():
    """Main entry point for the AI clip maker pipeline."""
    parser = argparse.ArgumentParser(
        description="Extract OCR-detected kill clips from Twitch Call of Duty streams."
    )
    parser.add_argument(
        "stream_input",
        nargs="?",
        help="Twitch VOD URL (https://twitch.tv/videos/...) or local video file path",
    )
    parser.add_argument(
        "--skip-detection",
        action="store_true",
        help="Skip kill detection and only download/chunk the video",
    )
    parser.add_argument(
        "--skip-extraction",
        action="store_true",
        help="Skip clip extraction (still detect kills)",
    )
    parser.add_argument(
        "--use-obs",
        action="store_true",
        help="Use latest video from OBS output folder instead of URL",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )
    parser.add_argument(
        "--ocr-backend",
        choices=["easyocr", "tesseract"],
        default="easyocr",
        help="OCR backend to use for kill detection (default: easyocr)",
    )
    parser.add_argument(
        "--gpu",
        type=int,
        default=0,
        help="GPU device index to use (default: 0 = first GPU). Use -1 to force CPU only",
    )
    parser.add_argument(
        "--no-gpu",
        action="store_true",
        help="Force CPU-only processing (ignore GPU)",
    )

    args = parser.parse_args()

    if args.verbose:
        logger.setLevel(logging.DEBUG)
        root_logger.setLevel(logging.DEBUG)

    log_section(logger, "🎮 AI CLIP MAKER - Call of Duty Kill Detection & Extraction")

    try:
        # Step 1: Get video file
        video_path = None
        if args.use_obs:
            log_info(logger, "🔍 Scanning OBS output folder for latest video...", Colors.CYAN)
            obs_videos = get_stream()
            if obs_videos:
                video_path = obs_videos[-1]  # Get latest
                log_success(logger, f"OBS video found: {Colors.BLUE}{video_path}{Colors.RESET}")
            else:
                log_error(logger, "No videos found in OBS output folder")
                return 1
        elif args.stream_input:
            if args.stream_input.startswith("http"):
                log_info(logger, f"📥 Downloading Twitch stream: {Colors.BLUE}{args.stream_input}{Colors.RESET}", Colors.CYAN)
                video_path = download_stream(args.stream_input)
                if not Path(video_path).exists():
                    log_error(logger, f"Failed to download stream: {args.stream_input}")
                    return 1
            else:
                # Local file path
                video_path = args.stream_input
                if not Path(video_path).exists():
                    log_error(logger, f"Video file not found: {video_path}")
                    return 1
        else:
            log_error(logger, "No input provided!")
            parser.print_help()
            return 1

        logger.info(f"📹 Using video: {Colors.BLUE}{video_path}{Colors.RESET}")

        # Step 2: Detect kills
        if args.skip_detection:
            log_warning(logger, "Skipping kill detection (--skip-detection flag set)")
            return 0

        # Lazy import heavy dependencies
        try:
            from detect_kills_ocr import FullScreenOCRKillDetector as KillDetectorClass
        except ImportError as e:
            log_error(logger, f"Failed to import FullScreenOCRKillDetector: {e}")
            logger.error("Please install required packages: pip install -r requirements.txt")
            return 1

        logger.info(f"🚀 Initializing OCR kill detector (backend: {Colors.YELLOW}{args.ocr_backend}{Colors.RESET})...")
        use_gpu = not args.no_gpu and args.gpu >= 0
        gpu_device = max(0, args.gpu)
        
        if use_gpu:
            logger.info(f"   GPU device: {Colors.GREEN}{gpu_device}{Colors.RESET}")
        else:
            logger.info(f"   {Colors.YELLOW}CPU-only mode{Colors.RESET}")
        
        detector = KillDetectorClass(
            ocr_backend=args.ocr_backend,
            use_gpu=use_gpu,
            gpu_device=gpu_device
        )

        logger.info("🔍 Detecting kills in video using OCR...")
        kill_events = detector.detect_kills_in_video(video_path)

        if not kill_events:
            log_warning(logger, "No kills detected in the video")
            return 0

        log_success(logger, f"Detected {len(kill_events)} kill events!")
        logger.info("")
        for i, event in enumerate(kill_events, 1):
            logger.info(
                f"  {Colors.CYAN}[{i}]{Colors.RESET} {Colors.MAGENTA}{event.timestamp:.1f}s{Colors.RESET} - "
                f"{Colors.YELLOW}{event.kill_type}{Colors.RESET} "
                f"({Colors.GREEN}{event.confidence:.2f}{Colors.RESET} confidence)"
            )
        logger.info("")

        # Step 3: Extract clips
        if args.skip_extraction:
            log_warning(logger, "Skipping clip extraction (--skip-extraction flag set)")
            return 0

        # Lazy import clip extractor
        try:
            from clip_extractor import ClipExtractor as ClipExtractorClass
        except ImportError as e:
            log_error(logger, f"Failed to import ClipExtractor: {e}")
            return 1

        logger.info("🎬 Initializing clip extractor...")
        extractor = ClipExtractorClass(video_path)

        logger.info("✂️  Extracting clips around kill events...")
        clips = extractor.extract_clips(kill_events)

        log_success(logger, f"Successfully extracted {len(clips)} clips!")
        extractor.save_clip_metadata(clips)

        for i, clip in enumerate(clips, 1):
            size_mb = clip['file_size'] / 1024 / 1024
            logger.info(
                f"  {Colors.CYAN}[{i}]{Colors.RESET} {Colors.BLUE}{Path(clip['path']).name}{Colors.RESET} "
                f"({Colors.GREEN}{size_mb:.1f} MB{Colors.RESET})"
            )
        logger.info("")

        log_section(logger, "✅ PIPELINE COMPLETE!")
        clips_dir = Path(video_path).parent / "clips"
        logger.info(f"Clips saved to: {Colors.GREEN}{clips_dir}{Colors.RESET}")

        return 0

    except KeyboardInterrupt:
        log_warning(logger, "⏹️  Pipeline interrupted by user")
        return 1
    except Exception as e:
        log_error(logger, f"Unexpected error", str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())