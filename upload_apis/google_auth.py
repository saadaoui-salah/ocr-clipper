import os
import json
import logging
from typing import Optional
from urllib.parse import urlencode, urlparse, parse_qs
import requests
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler

logger = logging.getLogger(__name__)


class OAuthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()

        query_components = parse_qs(urlparse(self.path).query)
        if "code" in query_components:
            self.server.auth_code = query_components["code"][0]
            self.wfile.write(b"<html><body style='font-family: sans-serif; text-align: center; padding-top: 50px;'>")
            self.wfile.write(b"<h1>Authentication Successful!</h1>")
            self.wfile.write(b"<p>You can now close this tab and return to the application.</p>")
            self.wfile.write(b"</body></html>")
        else:
            self.wfile.write(b"Authentication failed! No code received.")

    def log_message(self, format, *args):
        return


class GoogleAuth:
    def __init__(self,
                 token_file: str = "google_tokens.json",
                 ):
        """
        credentials_file: path to JSON downloaded from Google Cloud
        token_file: where tokens will be stored
        scopes: list of OAuth scopes
        """
        self.credentials_file = "credentials.json"
        self.token_file = token_file
        self.scopes = [
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/drive.file"
        ]

        self.client_id = None
        self.client_secret = None

        self.access_token = None
        self.refresh_token = None
        self.expiry = None

        self._load_credentials()
        self._load_tokens()

    def _load_credentials(self):
        with open(self.credentials_file, "r") as f:
            data = json.load(f)

        # supports both "installed" and "web"
        creds = data.get("installed") or data.get("web")

        self.client_id = creds["client_id"]
        self.client_secret = creds["client_secret"]

    def _load_tokens(self):
        if not os.path.exists(self.token_file):
            return

        with open(self.token_file, "r") as f:
            data = json.load(f)

        self.access_token = data.get("access_token")
        self.refresh_token = data.get("refresh_token")
        self.expiry = data.get("expiry")

    def _save_tokens(self, data):
        with open(self.token_file, "w") as f:
            json.dump(data, f, indent=2)

    def get_auth_url(self, redirect_uri: str = "http://localhost") -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.scopes),
            "access_type": "offline",
            "prompt": "consent"
        }

        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)

    def exchange_code(self, code: str, redirect_uri: str = "http://localhost"):
        token_url = "https://oauth2.googleapis.com/token"

        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri
        }

        resp = requests.post(token_url, data=payload)
        resp.raise_for_status()

        data = resp.json()

        self.access_token = data.get("access_token")
        self.refresh_token = data.get("refresh_token")
        self._save_tokens(data)

        logger.info("OAuth setup complete!")

    def authenticate(self):
        port = 8080
        redirect_uri = f"http://localhost:{port}"
        auth_url = self.get_auth_url(redirect_uri=redirect_uri)

        print(f"\n[AUTH] Opening browser for Google Authentication...")
        print(f"[AUTH] URL: {auth_url}\n")
        webbrowser.open(auth_url)

        server = HTTPServer(("localhost", port), OAuthHandler)
        server.auth_code = None
        server.handle_request()

        if server.auth_code:
            self.exchange_code(server.auth_code, redirect_uri=redirect_uri)
        else:
            raise Exception("Failed to get authentication code.")

    def refresh_access_token(self) -> Optional[str]:
        if not self.refresh_token:
            logger.info("No refresh token available. Triggering automated authentication...")
            try:
                self.authenticate()
                return self.access_token
            except Exception as e:
                logger.error(f"Automated authentication failed: {e}")
                return None

        token_url = "https://oauth2.googleapis.com/token"
        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "refresh_token": self.refresh_token,
            "grant_type": "refresh_token"
        }

        try:
            resp = requests.post(token_url, data=payload)
            resp.raise_for_status()
            data = resp.json()

            self.access_token = data.get("access_token")
            if not data.get('refresh_token'):
                # keep old refresh_token if not returned again
                data["refresh_token"] = self.refresh_token

            self._save_tokens(data)

            return self.access_token

        except Exception as e:
            logger.error(f"Token refresh failed: {e}. Attempting re-authentication...")
            try:
                self.authenticate()
                return self.access_token
            except Exception as auth_err:
                logger.error(f"Re-authentication failed: {auth_err}")
                return None

    def get_access_token(self) -> Optional[str]:
        if self.access_token:
            return self.access_token

        return self.refresh_access_token()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    auth = GoogleAuth()
    print("Checking Google Authentication...")
    token = auth.get_access_token()
    if token:
        print("\n[SUCCESS] Authentication is valid!")
    else:
        print("\n[ERROR] Authentication failed.")
