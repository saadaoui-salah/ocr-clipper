"""
Example script showing how to use the DEBUG MODE for OCR kill detection.

This demonstrates live debugging with visual overlays to help find the right 
position and text for kills.
"""

from detect_kills_ocr import FullScreenOCRKillDetector
import logging

# Configure logging to show debug info
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def example_debug_mode_display():
    """Example 1: Debug mode with LIVE DISPLAY using cv2.imshow()"""
    logger.info("="*70)
    logger.info("EXAMPLE 1: Debug Mode with Live Display")
    logger.info("="*70)
    logger.info("This will:")
    logger.info("  - Open cv2 windows showing detection overlays")
    logger.info("  - Display bounding boxes around detected text")
    logger.info("  - Show zones being scanned")
    logger.info("  - Highlight detected kills with cyan boxes")
    logger.info("  - Press 'q' in the window to quit")
    logger.info("")
    
    # Initialize detector with debug mode and live display
    detector = FullScreenOCRKillDetector(
        ocr_backend="easyocr",
        use_gpu=True,
        debug_mode=True,                    # ENABLE DEBUG MODE
        debug_dir="./debug_ocr",           # Where to save frames
        debug_display=True                 # LIVE cv2 display
    )
    
    # Process video
    video_path = "your_video.mp4"  # Replace with actual video
    
    try:
        kills = detector.detect_kills_in_video(
            video_path=video_path,
            max_frames=500,  # Process first 500 frames
            frame_skip=2     # Skip every other frame
        )
        
        logger.info(f"\nFound {len(kills)} kill events")
        for kill in kills:
            logger.info(f"  {kill.timestamp:.2f}s - {kill.detected_text}")
    
    except Exception as e:
        logger.error(f"Error: {e}")


def example_debug_mode_save_only():
    """Example 2: Debug mode with FRAME SAVING ONLY (no display)"""
    logger.info("="*70)
    logger.info("EXAMPLE 2: Debug Mode with Frame Saving")
    logger.info("="*70)
    logger.info("This will:")
    logger.info("  - Save debug frames to ./debug_ocr/ directory")
    logger.info("  - Show detection overlays (zones, detections, kills)")
    logger.info("  - Print detection summaries to console")
    logger.info("  - NOT open any windows")
    logger.info("")
    
    detector = FullScreenOCRKillDetector(
        ocr_backend="easyocr",
        use_gpu=True,
        debug_mode=True,                    # ENABLE DEBUG MODE
        debug_dir="./debug_ocr_saved",    # Where to save frames
        debug_display=False                # NO live display
    )
    
    video_path = "your_video.mp4"  # Replace with actual video
    
    try:
        kills = detector.detect_kills_in_video(
            video_path=video_path,
            max_frames=300,
            frame_skip=1    # Process every frame for detailed debug
        )
        
        logger.info(f"\nFound {len(kills)} kill events")
        logger.info(f"Check ./debug_ocr_saved/ for debug frames")
    
    except Exception as e:
        logger.error(f"Error: {e}")


def example_no_debug():
    """Example 3: Normal mode without debug (baseline)"""
    logger.info("="*70)
    logger.info("EXAMPLE 3: Normal Mode (No Debug)")
    logger.info("="*70)
    logger.info("This runs the detector normally without debug output")
    logger.info("")
    
    detector = FullScreenOCRKillDetector(
        ocr_backend="easyocr",
        use_gpu=True,
        debug_mode=False  # DEBUG DISABLED
    )
    
    video_path = "your_video.mp4"  # Replace with actual video
    
    try:
        kills = detector.detect_kills_in_video(video_path)
        logger.info(f"\nFound {len(kills)} kill events")
    
    except Exception as e:
        logger.error(f"Error: {e}")


def analyze_specific_frames():
    """Example 4: Debug specific frames from video"""
    logger.info("="*70)
    logger.info("EXAMPLE 4: Debug Specific Frames")
    logger.info("="*70)
    logger.info("This processes only a specific range of frames for focused debugging")
    logger.info("")
    
    detector = FullScreenOCRKillDetector(
        ocr_backend="easyocr",
        use_gpu=True,
        debug_mode=True,
        debug_dir="./debug_specific",
        debug_display=False
    )
    
    video_path = "your_video.mp4"
    
    try:
        # Process frames 1000-2000 (if you know where kills might be)
        kills = detector.detect_kills_in_video(
            video_path=video_path,
            start_frame=1000,      # Start at frame 1000
            end_frame=2000,        # End at frame 2000
            frame_skip=1           # Every frame for maximum detail
        )
        
        logger.info(f"\nAnalyzed frames 1000-2000, found {len(kills)} kills")
        logger.info("Check the debug frames to see:")
        logger.info("  - Which zones detected text")
        logger.info("  - What confidence scores were assigned")
        logger.info("  - Which detections were marked as kills")
    
    except Exception as e:
        logger.error(f"Error: {e}")


if __name__ == "__main__":
    print("\nDEBUG MODE EXAMPLES FOR OCR KILL DETECTION")
    print("=" * 70)
    print("\nAvailable examples:")
    print("  1. Live display mode (shows cv2 windows)")
    print("  2. Frame saving mode (saves to disk, no display)")
    print("  3. Normal mode (no debug output)")
    print("  4. Debug specific frame range (start_frame and end_frame)")
    print("  5. Debug frame range with frame skipping")
    print("\nEdit this file to select which example to run")
    print("Or import and use the FullScreenOCRKillDetector directly\n")
    
    # Uncomment ONE of these to run:
    
    # example_debug_mode_display()        # Option 1: Live display
    # example_debug_mode_save_only()      # Option 2: Save only
    # example_no_debug()                  # Option 3: Normal mode
    # analyze_specific_frames()           # Option 4: Specific frames
    
    print("\nTo use debug mode with start/end frames in your own code:")
    print("""
    from detect_kills_ocr import FullScreenOCRKillDetector
    
    # EXAMPLE 1: Debug frames 1000-2000
    detector = FullScreenOCRKillDetector(debug_mode=True, debug_display=True)
    kills = detector.detect_kills_in_video(
        "video.mp4",
        start_frame=1000,      # Start at frame 1000
        end_frame=2000,        # Stop at frame 2000
        frame_skip=1           # Process every frame
    )
    
    # EXAMPLE 2: Debug middle section with skipping
    detector = FullScreenOCRKillDetector(debug_mode=True, debug_dir="./debug")
    kills = detector.detect_kills_in_video(
        "video.mp4",
        start_frame=5000,      # Start at frame 5000
        end_frame=10000,       # Stop at frame 10000
        frame_skip=2           # Skip every other frame
    )
    
    # EXAMPLE 3: Debug specific time range (e.g., 30s to 60s in 30fps video)
    detector = FullScreenOCRKillDetector(debug_mode=True)
    kills = detector.detect_kills_in_video(
        "video.mp4",
        start_frame=900,       # Frame 30s * 30fps
        end_frame=1800,        # Frame 60s * 30fps
        frame_skip=1
    )
    """)

