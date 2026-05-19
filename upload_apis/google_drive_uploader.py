import json
import os
import logging
import requests
from pathlib import Path
import json
import requests
from requests_toolbelt.multipart.encoder import MultipartEncoder
from upload_apis.google_auth import GoogleAuth

logger = logging.getLogger(__name__)


class GoogleDriveUploader:
    def __init__(self):
        self.folder_id = os.getenv("GOOGLE_DRIVE_FOLDER_ID")
        self.base_url = "https://www.googleapis.com/drive/v3"

        self.auth = GoogleAuth()
        self.access_token = self.auth.refresh_access_token()

        if not self.access_token:
            logger.warning("Google Drive access token missing")

        if not self.folder_id:
            logger.info("No folder ID set, uploading to root")

    def file_exists_in_folder(self, filename: str) -> bool:
        """
        Check if a file with same name already exists in Drive folder
        """

        url = "https://www.googleapis.com/drive/v3/files"

        headers = {
            "Authorization": f"Bearer {self.access_token}"
        }

        query = f"'{self.folder_id}' in parents and name = '{filename}' and trashed = false"

        params = {
            "q": query,
            "fields": "files(id, name)"
        }

        resp = requests.get(url, headers=headers, params=params)

        if resp.status_code != 200:
            print("Drive check failed:", resp.text)
            return False

        files = resp.json().get("files", [])

        return len(files) > 0

    def upload_file(self, file_path, mime_type=None, name=None, parents=None):
        import json
        from pathlib import Path
        import requests

        file_path_obj = Path(file_path)

        if not file_path_obj.exists():
            print(f"File not found: {file_path}")
            return None

        name = name or file_path_obj.name

        if self.file_exists_in_folder(name):
            print(f"[SKIP] Already exists in Drive: {name}")
            return None

        metadata = {
            "name": name
        }

        if parents:
            metadata["parents"] = parents
        elif self.folder_id:
            metadata["parents"] = [self.folder_id]

        upload_url = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart"

        headers = {
            "Authorization": f"Bearer {self.access_token}"
        }

        try:
            with open(file_path_obj, "rb") as f:

                files = [
                    (
                        "metadata",
                        (None, json.dumps(metadata), "application/json; charset=UTF-8")
                    ),
                    (
                        "file",
                        (file_path_obj.name, f, mime_type or "application/octet-stream")
                    )
                ]

                resp = requests.post(upload_url, headers=headers, files=files)

            if resp.status_code not in (200, 201):
                return None

            return resp.json().get("id")

        except Exception as e:
            print(f"Upload error: {e}")
            return None
    # -------------------------
    # 🔥 IMPORTANT PART
    # -------------------------

    def delete_file(self, file_id: str) -> bool:
        """
        Permanently delete a file from Google Drive
        """

        url = f"{self.base_url}/files/{file_id}"

        headers = {
            "Authorization": f"Bearer {self.access_token}"
        }

        resp = requests.delete(url, headers=headers)

        if resp.status_code in (200, 204):
            print(f"[DELETE] File removed: {file_id}")
            return True

        print(f"[DELETE ERROR] {resp.text}")
        return False

    def fetch_all_files(self):
        """
        Fetch all files from the configured Drive folder
        """

        url = "https://www.googleapis.com/drive/v3/files"

        headers = {
            "Authorization": f"Bearer {self.access_token}"
        }

        params = {
            "q": f"'{self.folder_id}' in parents and trashed=false",
            "fields": "files(id, name, mimeType, createdTime)"
        }

        resp = requests.get(url, headers=headers, params=params)

        if resp.status_code != 200:
            print("Failed to fetch files:", resp.text)
            return []
        files = []
        for file in resp.json().get("files", []):
            file["drive_url"] = f"https://drive.google.com/uc?export=download&confirm=t&id={file['id']}"
            file_name = Path(file['name']).stem
            if 'scheduled' in file_name:
                continue
            file['title'] = file_name
            files.append(file)
        return files

    def make_public(self, file_id: str) -> bool:
        """Allow public access (required for Buffer)"""

        url = f"{self.base_url}/files/{file_id}/permissions"

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

        data = {
            "role": "reader",
            "type": "anyone"
        }

        resp = requests.post(url, json=data, headers=headers)

        if resp.status_code not in (200, 201):
            logger.error(f"Make public failed: {resp.text}")
            return False

        return True

    def get_direct_link(self, file_id: str) -> str:
        """Direct downloadable link usable by Buffer"""
        return f"https://drive.google.com/uc?export=download&id={file_id}"

    def rename_file_to_scheduled(self, file_id: str) -> bool:
        """
        Rename a file in Google Drive by replacing 'hooked' with 'scheduled' in the name
        """
        # Get current file metadata
        url = f"{self.base_url}/files/{file_id}"
        headers = {
            "Authorization": f"Bearer {self.access_token}"
        }
        params = {
            "fields": "name"
        }
        resp = requests.get(url, headers=headers, params=params)
        
        if resp.status_code != 200:
            logger.error(f"Failed to get file info: {resp.text}")
            return False
        
        current_name = resp.json().get("name", "")
        
        if "hook" not in current_name:
            logger.info(f"File already renamed or no 'hook' in name: {current_name}")
            return True
        
        new_name = current_name.replace("hook", "scheduled")
        
        # Update the file name
        update_url = f"{self.base_url}/files/{file_id}"
        data = {
            "name": new_name
        }
        resp = requests.patch(update_url, json=data, headers=headers)
        
        if resp.status_code == 200:
            logger.info(f"Renamed file from '{current_name}' to '{new_name}'")
            return True
        else:
            logger.error(f"Failed to rename file: {resp.text}")
            return False