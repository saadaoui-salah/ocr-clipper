
import argparse
import logging
import sys
from pathlib import Path
from read_stream import download_stream, get_stream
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


def select_video_from_obs(obs_videos):
    """
    Display list of videos from OBS folder and allow user to select one.
    
    Args:
        obs_videos: List of video paths
    
    Returns:
        Selected video path or None if user cancels
    """
    if not obs_videos:
        return None
    
    if len(obs_videos) == 1:
        return obs_videos[0]
    
    logger.info(f"\n{Colors.BRIGHT_CYAN}Found {len(obs_videos)} video(s) in OBS folder:{Colors.RESET}\n")
    
    for i, video_path in enumerate(obs_videos, 1):
        size_mb = os.path.getsize(video_path) / 1024 / 1024
        mod_time = os.path.getmtime(video_path)
        from datetime import datetime
        mod_time_str = datetime.fromtimestamp(mod_time).strftime("%Y-%m-%d %H:%M:%S")
        video_name = Path(video_path).name
        
        logger.info(
            f"  {Colors.CYAN}[{i}]{Colors.RESET} {Colors.BLUE}{video_name}{Colors.RESET} "
            f"({Colors.GREEN}{size_mb:.1f} MB{Colors.RESET}) - Modified: {Colors.YELLOW}{mod_time_str}{Colors.RESET}"
        )
    
    logger.info("")
    
    while True:
        try:
            choice = input(f"{Colors.BRIGHT_YELLOW}Select video (1-{len(obs_videos)}) or 'q' to quit: {Colors.RESET}")
            
            if choice.lower() == 'q':
                return None
            
            choice_idx = int(choice) - 1
            if 0 <= choice_idx < len(obs_videos):
                selected = obs_videos[choice_idx]
                logger.info(f"\n{Colors.GREEN}Selected: {Path(selected).name}{Colors.RESET}\n")
                return selected
            else:
                logger.warning(f"Invalid selection. Please choose between 1 and {len(obs_videos)}")
        except ValueError:
            logger.warning("Invalid input. Please enter a number or 'q'")
        except KeyboardInterrupt:
            return None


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

    # Vertical Conversion Arguments
    parser.add_argument(
        "--vertical",
        action="store_true",
        help="Enable vertical conversion (9:16) for TikTok/Reels/Shorts",
    )
    parser.add_argument(
        "--zoom",
        action="store_true",
        help="Enable gradual zoom-in effect during vertical conversion",
    )
    parser.add_argument(
        "--enhance",
        action="store_true",
        help="Enable brightness/contrast enhancement during vertical conversion",
    )
    parser.add_argument(
        "--blur",
        type=int,
        default=None,
        help="Blur kernel size for background in vertical conversion (must be odd)",
    )
    parser.add_argument(
        "--lut",
        type=str,
        default=None,
        help="Name of the LUT to apply (without .cube extension)",
    )

    # Upload Arguments
    parser.add_argument(
        "--upload",
        action="store_true",
        help="Enable automated uploading and scheduling to Google Drive/YouTube/TikTok",
    )
    parser.add_argument(
        "--upload-limit",
        type=int,
        default=10,
        help="Maximum number of clips to upload/schedule (default: 10)",
    )
    parser.add_argument(
        "--start-time",
        type=str,
        default=None,
        help="ISO format start time for scheduling (YYYY-MM-DDTHH:MM:SS)",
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
            log_info(logger, "🔍 Scanning OBS output folder for videos...", Colors.CYAN)
            obs_videos = get_stream()
            if obs_videos:
                video_path = select_video_from_obs(obs_videos)
                if not video_path:
                    log_warning(logger, "No video selected")
                    return 1
                log_success(logger, f"OBS video selected: {Colors.BLUE}{video_path}{Colors.RESET}")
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

        # Step 4: Vertical Conversion
        if args.vertical:
            log_section(logger, "📱 CONVERTING CLIPS TO VERTICAL")
            try:
                from editing.vertical_video_converter import VerticalVideoConverter
            except ImportError as e:
                log_error(logger, f"Failed to import VerticalVideoConverter: {e}")
                return 1

            converter = VerticalVideoConverter(
                enable_zoom=args.zoom,
                enable_enhancement=args.enhance,
                blur_strength=args.blur,
                use_gpu=not args.no_gpu and args.gpu >= 0,
                lut=args.lut
            )

            vertical_clips = []
            for i, clip in enumerate(clips, 1):
                clip_path = clip['path']
                output_path = clip_path.replace(".mp4", "_vertical.mp4")
                log_info(logger, f"[{i}/{len(clips)}] Converting {Path(clip_path).name}...", Colors.CYAN)
                
                try:
                    hooked_path = converter.convert(clip_path, output_path)
                    if hooked_path:
                        vertical_clips.append(hooked_path)
                        log_success(logger, f"Created: {Path(hooked_path).name}")
                except Exception as e:
                    log_error(logger, f"Failed to convert clip {clip_path}", str(e))

            log_success(logger, f"Successfully converted {len(vertical_clips)} clips to vertical!")

        # Step 5: Upload
        if args.upload:
            log_section(logger, "☁️ UPLOADING CLIPS")
            try:
                from upload_apis.uploader import MultiPlatformAutomation
                from datetime import datetime, timedelta
            except ImportError as e:
                log_error(logger, f"Failed to import uploader: {e}")
                return 1

            # Determine start time for scheduling
            if args.start_time:
                try:
                    # Try parsing ISO format
                    start_time = datetime.fromisoformat(args.start_time)
                except ValueError:
                    log_error(logger, f"Invalid start time format: {args.start_time}. Use ISO format (YYYY-MM-DDTHH:MM:SS)")
                    # Fallback to default
                    start_time = datetime.utcnow() + timedelta(days=2)
            else:
                # Default to 2 days + 5 minutes from now
                start_time = datetime.utcnow() + timedelta(minutes=5, days=2)

            log_info(logger, f"Scheduling starting from: {Colors.YELLOW}{start_time.isoformat()}{Colors.RESET}")
            
            bot = MultiPlatformAutomation(upload_limit=args.upload_limit)
            
            # The uploader scans the 'clips' directory by default if we point it there
            clips_dir = Path(video_path).parent / "clips"
            if not clips_dir.exists():
                log_error(logger, f"Clips directory not found: {clips_dir}")
                return 1
                
            bot.run(str(clips_dir), start_time)

        log_section(logger, "✅ PIPELINE COMPLETE!")
        clips_dir = Path(video_path).parent / "clips"
        logger.info(f"All processing finished. Clips: {Colors.GREEN}{clips_dir}{Colors.RESET}")

        return 0

    except KeyboardInterrupt:
        log_warning(logger, "⏹️  Pipeline interrupted by user")
        return 1
    except Exception as e:
        log_error(logger, f"Unexpected error", str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())