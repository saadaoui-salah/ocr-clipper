import requests
from config import BUFFER_API_KEY, BUFFER_YOUTUBE_CHANNEL_ID, BUFFER_INSTAGRAM_CHANNEL_ID, BUFFER_TIKTOK_CHANNEL_ID
from datetime import datetime, timedelta
BUFFER_API_URL = "https://api.buffer.com/"


HASHTAGS = "#kickstreamer #kickclips #kickgaming #livestream #streamerlife #waitforit #watchthis #insane #no way #wtf #clean #crazyplay #bestclip #cod #callofduty #warzone #mw3 #mw2 #codclips #gaming #gamer #fps #shooter"

def normalize_datetime(dt: str | None):
    if not dt:
        return None
    return dt.split(".")[0] + "Z" if "Z" not in dt else dt

MUTATION = """
mutation CreatePost($input: CreatePostInput!) {
  createPost(input: $input) {
    ... on PostActionSuccess {
      post {
        id
        text
        assets {
          id
          mimeType
        }
      }
    }
    ... on MutationError {
      message
    }
  }
}
"""

class BufferUploader:
    def __init__(self):
        self.headers = {
            "Authorization": f"Bearer {BUFFER_API_KEY}",
            "Content-Type": "application/json",
        }
        self.organization_id = self.get_organizations()

    def _run_mutation(self, mutation: str, variables: dict):
        response = requests.post(
            BUFFER_API_URL,
            json={"query": mutation, "variables": variables},
            headers=self.headers,
        )

        return response
    

    def get_organizations(self):
        url =BUFFER_API_URL
        query = """
        query GetOrganizations {
        account {
            organizations {
            id
            name
            ownerEmail
            }
        }
        }
        """
        response = requests.post(url, json={"query": query}, headers=self.headers)
        response.raise_for_status()
        return response.json()['data']['account']['organizations'][0]['id']


    def upload_to_youtube(
        self,
        media_url: str,
        title: str,
        description: str = HASHTAGS,
        category_id: str = "20",
        privacy: str = "public",
        license: str = "youtube",
        notify_subscribers: bool = True,
        embeddable: bool = True,
        made_for_kids: bool = False,
        due_at: str = None,
    ):
        variables = {
            "input": {
                "channelId": BUFFER_YOUTUBE_CHANNEL_ID,
                "text": description,

                # ✅ REQUIRED (your error says missing)
                "schedulingType": "automatic",
                "mode": "customScheduled",

                "dueAt": normalize_datetime(due_at),

                "assets": {
                    "videos": [
                        {"url": media_url}
                    ]
                },

                "metadata": {
                    "youtube": {
                        "title": title,
                        "categoryId": category_id,
                        "privacy": privacy,
                        "license": license,
                        "notifySubscribers": notify_subscribers,
                        "embeddable": embeddable,
                        "madeForKids": made_for_kids,
                    }
                },
            }
        }

        return self._run_mutation(MUTATION, variables)

    def upload_to_instagram(
        self,
        media_url: str,
        description: str = HASHTAGS,
        post_type: str = "reel",
        due_at: str = None,
    ):
        variables = {
            "input": {
                "channelId": BUFFER_INSTAGRAM_CHANNEL_ID,
                "text": description,

                "schedulingType": "automatic",
                "mode": "customScheduled",

                "dueAt": normalize_datetime(due_at),

                "assets": {
                    "videos": [
                        {
                            "url": media_url
                        }
                    ]
                },

                "metadata": {
                    "instagram": {
                        "type": post_type,
                        "shouldShareToFeed": True  # 🔥 REQUIRED FIX
                    }
                },
            }
        }

        return self._run_mutation(MUTATION, variables)

    def upload_to_tiktok(
        self,
        media_url: str,
        description: str = HASHTAGS,
        title: str = None,
        due_at: str = None,
    ):
        tiktok_metadata = {}

        if title:
            tiktok_metadata["title"] = title

        variables = {
            "input": {
                "channelId": BUFFER_TIKTOK_CHANNEL_ID,
                "text": description,

                # REQUIRED FIELDS
                "schedulingType": "automatic",
                "mode": "customScheduled",

                # NEVER NULL
                "dueAt": normalize_datetime(due_at),

                "assets": {
                    "videos": [
                        {
                            "url": media_url
                        }
                    ]
                },

                # FIX: never send null object
                "metadata": {
                    "tiktok": tiktok_metadata  # always dict, never None
                },
            }
        }

        return self._run_mutation(MUTATION, variables)