import argparse
from pathlib import Path
import ffmpeg


class VideoLUTProcessor:
    def __init__(self, lut: str = "AIW_MWIII_SuperSat_ShadowSeer"):
        self.lut_path = f"assets/luts/{lut}.cube"
        if not Path(self.lut_path).exists():
            raise FileNotFoundError(self.lut_path)

    def apply_lut(
        self,
        video_stream,
        overlay_size: int = 400,
        margin_right: int = 410,
        margin_bottom: int = 400,
    ):
        """
        Accepts an ffmpeg video stream object
        and returns processed ffmpeg stream.
        """
        # Split the stream because it's used twice
        split = video_stream.filter_multi_output('split')
        main_stream = split[0]
        face_stream = split[1]

        # Apply LUT to the main branch
        graded_video = (
            main_stream
            .filter("lut3d", file=self.lut_path)
        )

        # Circular facecam overlay on the second branch
        face_overlay = (
            face_stream
            .filter(
                "crop",
                overlay_size,
                overlay_size,
                f"in_w-{margin_right}",
                f"in_h-{margin_bottom}",
            )
            .filter("format", "rgba")
            .filter(
                "geq",
                lum="p(X,Y)",
                a=f"if(lte(hypot(X-{overlay_size//2},Y-{overlay_size//2}),{overlay_size//2}),255,0)"
            )
        )

        # Combine
        final_video = ffmpeg.overlay(
            graded_video,
            face_overlay,
            x=f"W-{margin_right}",
            y=f"H-{margin_bottom}"
        )

        return final_video


def main():
    parser = argparse.ArgumentParser(
        description="Apply LUT using ffmpeg-python"
    )

    parser.add_argument("-i", "--input", required=True)
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--lut", default="AIW_MWIII_SuperSat_ShadowSeer")

    args = parser.parse_args()

    if not Path(args.input).exists():
        raise FileNotFoundError(args.input)

    # Input stream
    input_stream = ffmpeg.input(args.input)

    processor = VideoLUTProcessor(args.lut)

    # Pass ONLY video stream
    processed_video = processor.apply_lut(
        input_stream.video
    )

    # Export with original audio
    (
        ffmpeg
        .output(
            processed_video,
            input_stream.audio,
            args.output,
            acodec="copy"
        )
        .overwrite_output()
        .run()
    )

    print(f"[+] Saved: {args.output}")


if __name__ == "__main__":
    main()