import os
import argparse
from pathlib import Path
import ffmpeg
from upload_apis.uploader import MultiPlatformAutomation
from editing.color_grader import VideoLUTProcessor
# 🔥 Windows temp fix
os.environ["TMPDIR"] = "D:/ffmpeg_tmp"
os.environ["TEMP"] = "D:/ffmpeg_tmp"
os.environ["TMP"] = "D:/ffmpeg_tmp"


class VideoTrimmer:
    """
    Class that accepts ffmpeg streams, ignores the first 5 seconds, and returns them.
    """
    def __init__(self, skip_sec: float = 5.0):
        self.skip_sec = skip_sec

    def trim(self, v_stream, a_stream):
        """
        Applies trim filters to video and audio streams.
        """
        v = v_stream.filter('trim', start=self.skip_sec).filter('setpts', 'PTS-STARTPTS')
        a = a_stream.filter('atrim', start=self.skip_sec).filter('asetpts', 'PTS-STARTPTS')
        return v, a


class FFmpegVideoBuilder(MultiPlatformAutomation):

    def __init__(self, input_folder, output_path, assets_folder, lut: str = "AIW_MWIII_SuperSat_ShadowSeer"):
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
        
        # Tools
        self.lut_proc = VideoLUTProcessor(lut)
        self.trimmer = VideoTrimmer(skip_sec=5.0)

    # -------------------------
    # FILE SCAN
    # -------------------------
    def _get_files(self):
        files = [f['file_path'] for f in self.scan_folder(self.input_folder)]
        files.sort()
        return files

    # -------------------------
    # STEP 1: JOIN WITH FILTERS (LUT + TRIM)
    # -------------------------
    def join_clips(self):
        files = self._get_files()
        
        streams = []
        target_w, target_h = 1920, 1080
        
        print(f"Processing {len(files)} clips for filtered join...")
        
        for f in files:
            inp = ffmpeg.input(f)
            
            # 1. Apply LUT & Facecam (Video only)
            v = self.lut_proc.apply_lut(inp.video)
            
            # 2. Trim first 5 seconds (Video + Audio)
            v, a = self.trimmer.trim(v, inp.audio)

            # 3. Normalize resolution (Scale + Padding to fit target while maintaining aspect ratio)
            v = (
                v
                .filter('scale', target_w, target_h, force_original_aspect_ratio='decrease')
                .filter('pad', target_w, target_h, '(ow-iw)/2', '(oh-ih)/2', color='black')
                .filter('setsar', '1')
            )
            
            # 🔥 IMPORTANT: Interleave [v1, a1, v2, a2, ...]
            streams.append(v)
            streams.append(a)
            
        # Concat Filter (Requires re-encode)
        joined = ffmpeg.concat(*streams, v=1, a=1).node
        
        out = ffmpeg.output(
            joined[0], # video
            joined[1], # audio
            self.temp_joined,
            vcodec="h264_nvenc",
            pix_fmt="yuv420p",
            preset="p1", 
            rc="vbr",
            cq=23,
            acodec="aac"
        )

        out.overwrite_output().run()
        print("✔ Clips processed and joined")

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
    parser.add_argument("--lut", default="AIW_MWIII_SuperSat_ShadowSeer")

    args = parser.parse_args()

    builder = FFmpegVideoBuilder(
        input_folder=args.folder,
        output_path=args.output,
        assets_folder=args.assets,
        lut=args.lut
    )

    builder.build()