import argparse
import json
import os
from pathlib import Path
import shutil
from datetime import datetime, timedelta
from typing import List, Dict
from upload_apis.google_drive_uploader import GoogleDriveUploader
from upload_apis.buffer_uploader import BufferUploader


class MultiPlatformAutomation:
    def __init__(self, uploaded_folder_name="uploaded", upload_limit=None):
        self.drive = GoogleDriveUploader()
        self.buffer = BufferUploader()

        self.uploaded_folder_name = uploaded_folder_name
        self.upload_limit = upload_limit

        self.upload_linit = None  # set to int to limit number of uploads per run

        self.spacing = {
            "youtube": int(24/4),
            "instagram": int(24/2),
            "tiktok": int(24/2),
        }

    # -----------------------------
    # FILE PARSING
    # -----------------------------

    def extract_number(self, filename: str) -> int:
        file_name = filename.split('_hooked')[0].split('.mp4')[0].split('_')
        return [int(file_name[-2]), int(file_name[-1])]

    # -----------------------------
    # SCAN + FILTER
    # -----------------------------

    def scan_folder(self, folder_path: str) -> List[Dict]:
        if not os.path.exists(folder_path):
            raise Exception(f"Folder not found: {folder_path}")

        files = []

        for f in os.listdir(folder_path):
            full_path = os.path.join(folder_path, f)

            if not os.path.isfile(full_path):
                continue

            if not f.lower().endswith(("mp4", "mov", "mkv", "webm")):
                continue
            files.append({
                "file_path": full_path,
                "title": os.path.splitext(f)[0],
                "number": self.extract_number(f)
            })

        files.sort(key=lambda x: x["number"])
        filtered = []

        for clip in files:
            if not filtered:
                filtered.append(clip)
                continue
            is_duplicated_1 = clip["number"][0] - filtered[-1]["number"][0] <= 6
            is_duplicated = clip["number"][1] - filtered[-1]["number"][1] <= 6
            if is_duplicated_1 and is_duplicated:
                continue
            filtered.append(clip)

        return filtered

    # -----------------------------
    # DRIVE UPLOAD PIPELINE
    # -----------------------------

    def upload_to_drive(self, clips: List[Dict]) -> List[Dict]:
        uploaded = []

        for clip in clips:
            print(f"[UPLOAD] {clip['title']}")

            file_id = self.drive.upload_file(clip["file_path"])

            if not file_id:
                print(f"[FAILED] {clip['title']}")
                continue

            self.drive.make_public(file_id)

            uploaded.append({
                **clip,
                "file_id": file_id,
                "drive_url": self.drive.get_direct_link(file_id)
            })

        return uploaded

    # -----------------------------
    # SCHEDULING
    # -----------------------------

    def schedule_generator(self, base_date: datetime, times: list[str]):
        """
        Infinite generator of scheduled datetime slots.
        Automatically rolls into next days.
        """

        # normalize times once
        parsed_times = [
            tuple(map(int, t.split(":")))
            for t in times
        ]

        day_offset = 0

        while True:
            for hour, minute in parsed_times:

                slot = base_date.replace(
                    hour=hour,
                    minute=minute,
                    second=0,
                    microsecond=0
                ) + timedelta(days=day_offset)

                # skip past times ONLY for first cycle
                if slot <= datetime.utcnow():
                    continue

                yield slot

            # after finishing a full day → move to next day
            day_offset += 1

    def schedule(self, clips, start_time=None):
        if start_time is None:
            start_time = datetime.utcnow() + timedelta(days=1)

        # Filter to only schedule files that don't have 'scheduled' in the name
        clips = [clip for clip in clips if "scheduled" not in clip["title"]]

        if not clips:
            print("No clips to schedule")
            return []

        # ✅ HARD-CODED DAILY SLOTS
        time_slots = ["10:00", "16:00", "22:00"]

        # build real schedule datetimes
        slots = self.schedule_generator(start_time, time_slots)

        results = []
        clip_index = 0

        for clip in clips:
            slot = next(slots)
            if self.upload_limit and len(results) >= self.upload_limit:
                print(f"Upload limit of {self.upload_limit} reached, stopping scheduling.")
                return results
            # get next clip
            if clip_index >= len(clips):
                print("No more clips to schedule")
                return results
       

            due_at = slot.isoformat() + "Z"

            res = self.buffer.upload_to_youtube(
                media_url=clip["drive_url"],
                title="Call Of Duty Kills",
                due_at=due_at
            )

            res = self.buffer.upload_to_instagram(
                media_url=clip["drive_url"],
                description="Call Of Duty Kills",
                due_at=due_at
            )

            res = self.buffer.upload_to_tiktok(
                media_url=clip["drive_url"],
                title="Call Of Duty Kills",
                due_at=due_at
            )
            if res.status_code != 200:
                print(f"[ERROR] Failed to schedule {clip['title']} on Buffer: {res.text}")
                continue
            # Rename the file in Drive after scheduling
            self.drive.rename_file_to_scheduled(clip["id"])

            results.append({
                "due_at": due_at,
                "response": res,
                'clip': clip
            })
        json.dump(results, open('uploaded.json','w'))
        return results

    # -----------------------------
    # LOCAL MOVE
    # -----------------------------

    def move_to_uploaded(self, clip: Dict, base_folder: str):
        uploaded_dir = os.path.join(base_folder, self.uploaded_folder_name)

        if not os.path.exists(uploaded_dir):
            os.makedirs(uploaded_dir)

        file_name = os.path.basename(clip["file_path"])
        new_path = os.path.join(uploaded_dir, file_name)

        try:
            shutil.move(clip["file_path"], new_path)
        except Exception as e:
            print(f"[MOVE ERROR] {file_name}: {e}")

    # -----------------------------
    # FULL PIPELINE
    # -----------------------------

    def run(self, folder_path: str, start_time: datetime = None):
        print("[INFO] Scanning folder...")
        clips = self.scan_folder(folder_path)

        print(f"[INFO] Found {len(clips)} valid clips")

        print("[INFO] fetching drive clips")
        drive_clips = self.drive.fetch_all_files()
        drive_files_names = [clip['name'] for clip in drive_clips ]
        to_upload_clips = [ clip for clip in clips if Path(clip['file_path']).name not in drive_files_names ]
        #drive_clips_ids = [clip['id'] for clip in drive_clips]
        #for dr in drive_clips_ids:
        #    self.drive.delete_file(dr)
        #return
        if to_upload_clips:
            print(f"[INFO] {len(to_upload_clips)} clips to upload")
            drive_clips = self.upload_to_drive(to_upload_clips)
        
        results = self.schedule(drive_clips[10:], start_time)

        print("[INFO] Moving files to uploaded folder...")

        for clip in clips:
            os.remove(clip["file_path"])
        
        print("\n===== RESULTS =====")
        for r in results:
            print(f"Scheduled at [Youtube, Instagram, TikTok] → {r['due_at']}")

        return results


#ffmpeg -i "clips_with_hooks\hook_repeat_20260506_182933.mp4" -filter_complex "[0:v]lut3d=./assets/luts/AIW_Caldera_CodakV4.cube[graded];[0:v]format=rgba,crop=400:400:in_w-410:in_h-400,geq='p(X,Y)':a='if(lte(hypot(X-200,Y-200),200),255,0)'[face];[graded][face]overlay=W-410:H-400" -c:a copy output_neon.mp4