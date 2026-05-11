from moviepy import ImageClip, ColorClip, CompositeVideoClip, concatenate_videoclips

# --- CONFIGURATION ---
KICK_IMG = "banners/kick.png"
TWITCH_IMG = "banners/twitch.png"
OUTPUT_PATH = "assets/combined_banners.mov"

BANNER_HEIGHT = 300
TRANS_TIME = 0.5
STAY_TIME = 20.0
GAP_TIME = 10.0  # The "Sleep" duration between banners

def get_moving_banner(image_path, duration):
    banner = ImageClip(image_path, transparent=True)
    banner = banner.resized(height=BANNER_HEIGHT).with_duration(duration)
    w = banner.w

    def pos_func(t):
        # Slide In
        if t < TRANS_TIME:
            return (w * (1 - (t / TRANS_TIME)), 0)
        # Stay
        elif t < TRANS_TIME + STAY_TIME:
            return (0, 0)
        # Slide Out
        elif t < TRANS_TIME + STAY_TIME + TRANS_TIME:
            rel_t = t - (TRANS_TIME + STAY_TIME)
            return (w * (rel_t / TRANS_TIME), 0)
        # Hidden
        return (w, 0)

    # Create transparent base for this specific clip
    bg = ColorClip(size=(w, BANNER_HEIGHT), color=(0,0,0)).with_duration(duration)
    bg.mask = ColorClip(size=(w, BANNER_HEIGHT), is_mask=True, color=0).with_duration(duration)
    
    moving = banner.with_position(pos_func)
    return CompositeVideoClip([bg, moving], size=(w, BANNER_HEIGHT), bg_color=None)

def create_combined_asset():
    # 1. Generate individual movement clips
    # Total animation time is TRANS + STAY + TRANS (~4.6s)
    anim_duration = (TRANS_TIME * 2) + STAY_TIME
    
    kick_clip = get_moving_banner(KICK_IMG, anim_duration)
    twitch_clip = get_moving_banner(TWITCH_IMG, anim_duration)
    
    # 2. Create the 10-second "Gap" (Transparent Silence)
    # We use the width of the kick clip for consistency
    gap = ColorClip(size=(kick_clip.w, BANNER_HEIGHT), color=(0,0,0)).with_duration(GAP_TIME)
    gap.mask = ColorClip(size=(kick_clip.w, BANNER_HEIGHT), is_mask=True, color=0).with_duration(GAP_TIME)

    # 3. Sequence them: Kick -> Gap -> Twitch -> Gap
    final_sequence = concatenate_videoclips([kick_clip, gap, twitch_clip, gap], method="compose")

    # 4. Export as High-Quality Transparent MOV
    final_sequence.write_videofile(
        OUTPUT_PATH,
        fps=90, # 120 is unnecessary for UI and slows down your PC
        codec="png",
        ffmpeg_params=["-pix_fmt", "rgba"],
        audio=False
    )

if __name__ == "__main__":
    create_combined_asset()