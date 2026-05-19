import os
import ffmpeg
import whisper
import asyncio
import edge_tts
import random
import json
import re
import time


class ProductionVoiceSystem:
    """
    Production-ready TTS system using Edge-TTS.
    - fallback voices
    - retry system
    - text sanitization
    - stable output for video pipelines
    """

    def __init__(self):

        # ordered by quality → stability
        self.voices = [
            "en-GB-RyanNeural",
        ]

        self.default_rate = None
        self.max_retries = 3
        self.data = json.load(open('./assets/hooks.json','r'))
    # ---------------------------
    # CLEAN TEXT (IMPORTANT)
    # ---------------------------
    def clean_text(self, text: str) -> str:

        text = str(text)

        # remove weird unicode / emojis that break TTS
        text = re.sub(r"[^\x00-\x7F]+", " ", text)

        # remove excessive spaces
        text = re.sub(r"\s+", " ", text).strip()

        # avoid empty input
        if not text:
            raise ValueError("TTS input is empty after cleaning")

        return text

    # ---------------------------
    # MAIN GENERATE FUNCTION
    # ---------------------------
    def generate(self, output_path: str):
        text = random.choice(self.data["hooks"])
        text = self.clean_text(text)

        last_error = None

        for voice in self.voices:

            for attempt in range(self.max_retries):

                try:
                    print(f"[TTS] Voice={voice} Attempt={attempt+1}")

                    asyncio.run(
                        self._run_tts(text, voice, output_path)
                    )

                    print(f"[TTS] SUCCESS → {voice}")
                    return output_path

                except Exception as e:
                    last_error = e
                    print(f"[TTS] FAIL → {voice}: {e}")
                    time.sleep(0.5)  # small backoff

        raise RuntimeError(f"TTS failed completely: {last_error}")

    # ---------------------------
    # INTERNAL EDGE CALL
    # ---------------------------
    async def _run_tts(self, text, voice, output_path):

        tts = edge_tts.Communicate(
            text=text,
            voice=voice,
            pitch="-10Hz"
        )

        await tts.save(output_path)



class ViralHookVideoPipeline(ProductionVoiceSystem):
    """
    Viral Shorts pipeline:
    - Edge-TTS voice
    - Whisper word timestamps
    - TikTok-style ASS captions
    - FFmpeg rendering (safe subtitle burn)
    """

    def __init__(self):
        self.whisper_model = whisper.load_model("base")
        super().__init__()


    # ---------------------------
    # 2. Whisper timestamps
    # ---------------------------
    def get_word_timings(self, audio_path):
        result = self.whisper_model.transcribe(
            audio_path,
            word_timestamps=True
        )

        words = []
        for segment in result["segments"]:
            if "words" in segment:
                for w in segment["words"]:
                    words.append({
                        "word": w["word"].strip(),
                        "start": w["start"],
                        "end": w["end"]
                    })

        return words

    # ---------------------------
    # 3. ASS time format
    # ---------------------------
    def fmt_time(self, seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = seconds % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    # ---------------------------
    # 4. Build viral subtitles
    # ---------------------------
    def build_ass(self, words, output_file="subs.ass"):

        header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Style: Default,Bebas Neue,58,&H00FFFFFF,&H00000000,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,3,2,10,10,10,1

[Events]
"""

        highlight_words = self.data['highlight']

        events = []
        group = []
        group_size = 3

        for w in words:
            group.append(w)

            if len(group) == group_size:

                start = self.fmt_time(group[0]["start"])
                end = self.fmt_time(group[-1]["end"])

                text_parts = []

                for x in group:
                    word = x["word"]

                    if any(highlight_word in word.lower() for highlight_word in highlight_words):
                        text_parts.append(
                            "{\\fad(80,80)\\c&H00FFFF&\\fs60}" + word
                        )
                    else:
                        text_parts.append(
                            "{\\fad(80,80)\\c&HFFFFFF&\\fs52}" + word
                        )

                text = " ".join(text_parts)

                # 🔥 SAFE POSITION (important fix)
                line = (
                    f"Dialogue: 0,{start},{end},Default,,0,0,0,,"
                    f"{{\\an2\\pos(540,1350)}}{text}"
                )

                events.append(line)
                group = []

        # leftover words
        if group:
            start = self.fmt_time(group[0]["start"])
            end = self.fmt_time(group[-1]["end"])
            text = " ".join([x["word"] for x in group])

            events.append(
                f"Dialogue: 0,{start},{end},Default,,0,0,0,,"
                f"{{\\an2\\pos(540,1350)}}{text}"
            )

        with open(output_file, "w", encoding="utf-8") as f:
            f.write(header + "\n".join(events))

        return output_file

    def has_audio(self, input_path: str) -> bool:
        """Check if the input video has an audio stream."""
        try:
            probe = ffmpeg.probe(input_path)
            return any(stream['codec_type'] == 'audio' for stream in probe['streams'])
        except Exception:
            return False

    # ---------------------------
    # 5. Burn subtitles (FIXED)
    # ---------------------------
    def burn_subtitles(self, video_path, ass_file, voice_audio, output_path):

        video_input = ffmpeg.input(video_path)
        voice_input = ffmpeg.input(voice_audio)

        # 1. Handle Audio (Voice and optional Gameplay)
        if self.has_audio(video_path):
            # Mix voice and gameplay, but ensure it doesn't truncate to voice
            mixed_audio = ffmpeg.filter(
                [voice_input.audio, video_input.audio],
                'amix',
                inputs=2,
                duration='longest'
            )
        else:
            mixed_audio = voice_input.audio

        # 2. Gameplay (already handled in vertical_video_converter.py)
        graded = video_input.video

        # 3. Burn Subtitles
        v_final = graded.filter(
            'subtitles',
            ass_file,
            force_style='Fontsize=52,Outline=2,Shadow=1'
        )

        # 6. Output
        try:
            (
                ffmpeg
                .output(
                    v_final,
                    mixed_audio,
                    output_path,
                    vcodec='libx264',
                    acodec='aac',
                    audio_bitrate='192k'
                )
                .overwrite_output()
                .run(capture_stdout=True, capture_stderr=True)
            )
        except ffmpeg.Error as e:
            print("FFmpeg stdout:", e.stdout.decode('utf8'))
            print("FFmpeg stderr:", e.stderr.decode('utf8'))
            raise e

    # ---------------------------
    # 6. FULL PIPELINE
    # ---------------------------
    def apply_hook(self, video_stream, audio_stream=None, input_name="clip"):
        """
        Accepts ffmpeg video and audio streams, returns processed streams and temp files for cleanup.
        """
        print(f"[{input_name}] [1/3] Generating voice...")
        audio_path = f"temp_hook_{input_name}.mp3"
        self.generate(audio_path)

        print(f"[{input_name}] [2/3] Extracting word timings...")
        words = self.get_word_timings(audio_path)

        print(f"[{input_name}] [3/3] Building captions...")
        ass_file = f"subs_{input_name}.ass"
        self.build_ass(words, output_file=ass_file)

        # Input voice audio as a stream
        voice_audio_stream = ffmpeg.input(audio_path).audio

        # Mix audio: Voice + Gameplay (if exists)
        if audio_stream:
            mixed_audio = ffmpeg.filter(
                [voice_audio_stream, audio_stream],
                'amix',
                inputs=2,
                duration='longest'
            )
        else:
            mixed_audio = voice_audio_stream

        # Burn Subtitles into video stream
        v_final = video_stream.filter(
            'subtitles',
            filename=ass_file,
            force_style='Fontsize=52,Outline=2,Shadow=1'
        )

        return v_final, mixed_audio, [audio_path, ass_file]

    def process(self, video_path, output_path):

        print("[1/4] Generating voice...")
        audio_path = "temp_hook.mp3"
        self.generate(audio_path)

        print("[2/4] Extracting word timings...")
        words = self.get_word_timings(audio_path)

        print("[3/4] Building captions...")
        ass_file = self.build_ass(words)

        print("[4/4] Rendering video...")
        self.burn_subtitles(video_path, ass_file, audio_path, output_path)

        os.remove(audio_path)
        os.remove(ass_file)

        print("DONE ✔")
        return output_path


# ---------------------------
# CLI
# ---------------------------
import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--output", default="output.mp4")

    args = parser.parse_args()

    pipeline = ViralHookVideoPipeline()

    result = pipeline.process(
        args.video,
        args.output
    )

    print("Saved:", result)


if __name__ == "__main__":
    main()