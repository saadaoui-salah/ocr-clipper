import os
import argparse
from pathlib import Path
import ffmpeg
from upload_apis.uploader import MultiPlatformAutomation
# 🔥 Windows temp fix
os.environ["TMPDIR"] = "D:/ffmpeg_tmp"
os.environ["TEMP"] = "D:/ffmpeg_tmp"
os.environ["TMP"] = "D:/ffmpeg_tmp"


class FFmpegVideoBuilder(MultiPlatformAutomation):

    def __init__(self, input_folder, output_path, assets_folder):
        self.input_folder = input_folder
        self.output_path = output_path
        self.assets_folder = assets_folder
        self.temp_folder = "tmp" 
        os.makedirs(self.temp_folder, exist_ok=True)

        self.temp_joined = os.path.join(self.temp_folder, "joined.mp4")

        # 🎛️ ONLY POSITIONING (no animation logic here)
        self.cfg = {
            "x": 200,
            "y": 20,
            "interval": 20,   # Show Kick banner at 5 seconds
            "duration": 15,
            "kick_start": 5,  # Show Kick banner at 5 seconds
        }

        # 🎬 PRE-ANIMATED ASSETS (IMPORTANT)
        self.kick = os.path.join(assets_folder, "combined_banners.mov")

    # -------------------------
    # FILE SCAN
    # -------------------------
    def _get_files(self):
        files = [f['file_path'] for f in self.scan_folder(self.input_folder)]
        files.sort()
        return files

    # -------------------------
    # CONCAT FAST
    # -------------------------
    def _create_concat(self, files):
        path = os.path.join(self.temp_folder, "concat.txt")

        with open(path, "w") as f:
            for file in files:
                f.write(f"file '{Path(file).resolve()}'\n")

        return path

    # -------------------------
    # STEP 1: FAST JOIN (NO RE-ENCODE)
    # -------------------------
    def join_clips(self):
        files = self._get_files()
        concat_file = self._create_concat(files)

        stream = ffmpeg.input(concat_file, format="concat", safe=0)

        out = ffmpeg.output(
            stream,
            self.temp_joined,
            c="copy"
        )

        ffmpeg.run(out, overwrite_output=True)

        print("✔ Clips joined fast")

    # -------------------------
    # STEP 2: FAST GPU RENDER + ANIMATED OVERLAYS
    # -------------------------
    def add_banners(self):
        kick_path = self.kick.replace(".webm", ".mov")

        # 1. Get main video info to know the width (W)
        probe = ffmpeg.probe(self.temp_joined)
        video_stream = next((stream for stream in probe['streams'] if stream['codec_type'] == 'video'), None)
        main_w = int(video_stream['width'])

        # 2. Get banner info to know their width (w)
        # Assuming both banners have the same width
        banner_probe = ffmpeg.probe(kick_path)
        banner_stream = next((stream for stream in banner_probe['streams'] if stream['codec_type'] == 'video'), None)
        overlay_w = int(banner_stream['width'])

        # 3. Calculate Right-Align X
        # This puts the "0" point of your animation at the right edge of the video
        right_x = main_w - overlay_w

        video = ffmpeg.input(self.temp_joined)
        kick_stream = ffmpeg.input(kick_path, stream_loop=-1, itsoffset=self.cfg["kick_start"])

        # 4. Use right_x instead of self.cfg["x"]
        v = ffmpeg.filter([video, kick_stream], 'overlay', x=right_x, y=self.cfg["y"], format='auto', shortest=1)

        out = ffmpeg.output(
            v,
            self.output_path,
            vcodec="h264_nvenc",
            pix_fmt="yuv420p",
            preset="p1", 
            rc="vbr",
            cq=23,
            acodec="aac",
            movflags="+faststart"
        )

        ffmpeg.run(out, overwrite_output=True)
    # -------------------------
    def build(self):
        try:
            self.join_clips()
            self.add_banners()
        finally:
            # 🧹 Cleanup safely
            import shutil
            import time
            
            # Give Windows a moment to release the file handle
            time.sleep(1) 
            
            if os.path.exists(self.temp_folder):
                # ignore_errors=True prevents the script from crashing if a file is stubborn
                shutil.rmtree(self.temp_folder, ignore_errors=True)
                print("✔ Temporary files cleaned up")


# -------------------------
# CLI
# -------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument("--folder", required=True)
    parser.add_argument("--assets", required=True)
    parser.add_argument("--output", default="output.mp4")

    args = parser.parse_args()

    builder = FFmpegVideoBuilder(
        input_folder=args.folder,
        output_path=args.output,
        assets_folder=args.assets
    )

    builder.build()