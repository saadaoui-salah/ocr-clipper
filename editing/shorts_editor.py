import os
import argparse
from pathlib import Path
import ffmpeg
from editing.color_grader import VideoLUTProcessor
from editing.vertical_video_converter import VerticalVideoConverter
from editing.hook import ViralHookVideoPipeline

class ShortsEditor:
    def __init__(self, lut_name="AIW_MWIII_SuperSat_ShadowSeer"):
        self.lut_processor = VideoLUTProcessor(lut_name)
        self.vertical_converter = VerticalVideoConverter(
            enable_enhancement=True
        )
        self.hook_pipeline = ViralHookVideoPipeline()
        
        # Facecam Configuration
        self.facecam_config = {
            "size": 240,
            "margin_right": 260,
            "margin_bottom": 260
        }

    def has_audio(self, input_path):
        try:
            probe = ffmpeg.probe(str(input_path))
            return any(stream['codec_type'] == 'audio' for stream in probe['streams'])
        except Exception:
            return False

    def process_video(self, input_path, output_path):
        input_path = Path(input_path)
        input_name = input_path.stem
        
        print(f"\n--- Processing: {input_path.name} ---")
        
        # 0. Input Stream
        input_stream = ffmpeg.input(str(input_path))
        v_stream = input_stream.video
        
        # Only extract audio if it exists
        if self.has_audio(input_path):
            a_stream = input_stream.audio
        else:
            print(f"[{input_name}] No gameplay audio detected.")
            a_stream = None

        # 1. Apply LUT and Facecam
        print(f"[{input_name}] Applying LUT & Facecam...")
        v_stream = self.lut_processor.apply_lut(
            v_stream,
            overlay_size=self.facecam_config["size"],
            margin_right=self.facecam_config["margin_right"],
            margin_bottom=self.facecam_config["margin_bottom"]
        )
        
        # 2. Convert to Vertical
        print(f"[{input_name}] Converting to Vertical...")
        v_stream = self.vertical_converter.apply_vertical_transform(v_stream)

        # 3. Add Hooks and Captions
        print(f"[{input_name}] Adding Hooks & Captions...")
        v_stream, a_stream, temp_files = self.hook_pipeline.apply_hook(
            v_stream, a_stream, input_name=input_name
        )

        # 4. Final Output (Single execution)
        print(f"[{input_name}] Executing final FFmpeg pipeline...")
        try:
            (
                ffmpeg
                .output(
                    v_stream,
                    a_stream,
                    str(output_path),
                    vcodec='libx264',
                    acodec='aac',
                    audio_bitrate='192k',
                    pix_fmt='yuv420p',
                    preset='fast'
                )
                .overwrite_output()
                .run(capture_stdout=True, capture_stderr=True)
            )
            print(f"✅ COMPLETED: {output_path}")
        except ffmpeg.Error as e:
            print(f"❌ FFmpeg error!")
            if e.stderr:
                print(f"--- FFmpeg STDERR ---\n{e.stderr.decode('utf-8')}\n---------------------")
            raise e
        finally:
            # Cleanup transient assets (voice audio and subtitles)
            for f in temp_files:
                if os.path.exists(f):
                    try:
                        os.remove(f)
                    except Exception as cleanup_err:
                        print(f"Warning: Failed to cleanup {f}: {cleanup_err}")

    def process_folder(self, input_folder, output_folder):
        input_folder = Path(input_folder)
        output_folder = Path(output_folder)
        output_folder.mkdir(parents=True, exist_ok=True)

        video_extensions = ['.mp4', '.mov', '.mkv', '.avi']
        videos = [f for f in input_folder.iterdir() if f.suffix.lower() in video_extensions]

        print(f"Found {len(videos)} videos in {input_folder}")

        for video in videos:
            output_path = output_folder / f"short_{video.name}"
            try:
                self.process_video(video, output_path)
            except Exception as e:
                print(f"❌ Failed to process {video.name}: {e}")

def main():
    parser = argparse.ArgumentParser(description="Shorts Editor: LUT -> Vertical -> Hooks")
    parser.add_argument("--input", required=True, help="Input folder with horizontal clips")
    parser.add_argument("--output", required=True, help="Output folder for vertical shorts")
    parser.add_argument("--lut", default="AIW_MWIII_SuperSat_ShadowSeer", help="LUT name to apply")

    args = parser.parse_args()

    editor = ShortsEditor(lut_name=args.lut)
    editor.process_folder(args.input, args.output)

if __name__ == "__main__":
    main()
