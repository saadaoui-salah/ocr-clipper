import os
import requests
import logging
from pathlib import Path
from typing import Optional, List

logger = logging.getLogger(__name__)


class BufferUploader:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv('BUFFER_API_KEY')
        self.base_url = "https://api.bufferapp.com/1"
        if not self.api_key:
            logger.warning("BUFFER_API_KEY not set - uploads disabled")
    
    def upload_clip(self, clip_path: str, caption: str = "") -> bool:
        if not self.api_key:
            return False
        
        try:
            clip_path = Path(clip_path)
            if not clip_path.exists():
                logger.error(f"Clip file not found: {clip_path}")
                return False
            
            file_size = clip_path.stat().st_size
            if file_size == 0:
                logger.error(f"Clip file is empty: {clip_path}")
                return False
            
            with open(clip_path, 'rb') as f:
                files = {'media': f}
                data = {
                    'access_token': self.api_key,
                    'text': caption if caption else f"Kill Clip: {clip_path.stem}"
                }
                
                resp = requests.post(
                    f"{self.base_url}/updates/create",
                    files=files,
                    data=data,
                    timeout=60
                )
                
                if resp.status_code in [200, 201]:
                    logger.info(f"Uploaded to Buffer: {clip_path.name}")
                    return True
                else:
                    logger.error(f"Buffer upload failed ({resp.status_code}): {resp.text}")
                    return False
        
        except Exception as e:
            logger.error(f"Error uploading to Buffer: {e}")
            return False
    
    def upload_clips(self, clip_paths: List[str], caption_template: str = "") -> int:
        uploaded = 0
        for path in clip_paths:
            caption = caption_template.format(path=path) if caption_template else ""
            if self.upload_clip(path, caption):
                uploaded += 1
        return uploaded
