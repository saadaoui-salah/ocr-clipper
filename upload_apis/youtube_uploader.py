"""
YouTube Video Uploader & Scheduler
----------------------------------
Set video metadata (hashtags, title, category, kids safety, description) and upload/schedule to YouTube via API.
Requires Google API credentials (OAuth2) and the google-api-python-client package.
"""

import os
from datetime import datetime, timedelta
from typing import List, Optional

from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

# YouTube API scopes
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

class YouTubeVideoMetadata:
    def __init__(self,
                 title: str,
                 description: str,
                 hashtags: List[str],
                 category_id: int = 22,
                 made_for_kids: bool = False,
                 schedule_time: Optional[datetime] = None):
        self.title = title
        self.description = description
        self.hashtags = hashtags
        self.category_id = category_id
        self.made_for_kids = made_for_kids
        self.schedule_time = schedule_time

    def full_description(self) -> str:
        tags = ' '.join(f'#{tag}' for tag in self.hashtags)
        return f"{self.description}\n\n{tags}"


def get_authenticated_service(credentials_path: str):
    """Authenticate and return YouTube API service."""
    flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
    credentials = flow.run_local_server(port=0)
    return build("youtube", "v3", credentials=credentials)


def upload_and_schedule_video(
    video_path: str,
    metadata: YouTubeVideoMetadata,
    credentials_path: str = "client_secrets.json"
) -> None:
    """
    Uploads a video to YouTube with the given metadata and schedules it if schedule_time is set.
    Requires OAuth2 credentials and google-api-python-client.
    """
    try:
        # Authenticate
        youtube = get_authenticated_service(credentials_path)

        # Prepare video metadata
        body = {
            "snippet": {
                "title": metadata.title,
                "description": metadata.full_description(),
                "tags": metadata.hashtags,
                "categoryId": str(metadata.category_id)
            },
            "status": {
                "privacyStatus": "private" if metadata.schedule_time else "public",
                "madeForKids": metadata.made_for_kids
            }
        }

        # Add scheduling if specified
        if metadata.schedule_time:
            body["status"]["publishAt"] = metadata.schedule_time.isoformat() + "Z"  # ISO 8601 format

        # Prepare media file
        media = MediaFileUpload(video_path, chunksize=-1, resumable=True)

        # Upload request
        request = youtube.videos().insert(
            part=",".join(body.keys()),
            body=body,
            media_body=media
        )

        # Execute upload
        response = request.execute()

        print(f"✅ Video uploaded successfully!")
        print(f"Video ID: {response['id']}")
        print(f"Title: {metadata.title}")
        if metadata.schedule_time:
            print(f"Scheduled for: {metadata.schedule_time}")
        else:
            print("Published immediately.")

    except HttpError as e:
        print(f"❌ An HTTP error occurred: {e}")
    except Exception as e:
        print(f"❌ An error occurred: {e}")