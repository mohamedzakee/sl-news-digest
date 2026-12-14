"""Run once on your own computer to get the YouTube refresh token for the GitHub secrets.

1. Download your OAuth client (type "Desktop app") from Google Cloud as client_secret.json next to this file.
2. pip install google-auth-oauthlib
3. python video/get_token.py   -> sign in with the Google account that owns the channel.
Never commit client_secret.json or the printed token.
"""
import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

path = Path(__file__).parent / "client_secret.json"
flow = InstalledAppFlow.from_client_secrets_file(str(path), ["https://www.googleapis.com/auth/youtube.upload"])
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
client = json.loads(path.read_text())["installed"]
print("\nAdd these as GitHub repository secrets (Settings > Secrets and variables > Actions):\n")
print("YT_CLIENT_ID     =", client["client_id"])
print("YT_CLIENT_SECRET =", client["client_secret"])
print("YT_REFRESH_TOKEN =", creds.refresh_token)
