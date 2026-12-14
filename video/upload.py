"""Uploads out/short.mp4 to YouTube using out/meta.json.

Needs env vars YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (see video/get_token.py).
YT_PRIVACY defaults to "private" so each video can be checked before it goes public.

Usage: python video/upload.py out/
"""
import json
import os
import sys
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

out = Path(sys.argv[1])
meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
creds = Credentials(
    None,
    refresh_token=os.environ["YT_REFRESH_TOKEN"],
    client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"],
    token_uri="https://oauth2.googleapis.com/token",
    scopes=["https://www.googleapis.com/auth/youtube.upload"],
)
body = {
    "snippet": {
        "title": meta["title"],
        "description": meta["description"],
        "tags": meta["tags"],
        "categoryId": "25",  # News & Politics
        "defaultLanguage": "ta",
        "defaultAudioLanguage": "ta",
    },
    "status": {
        "privacyStatus": os.environ.get("YT_PRIVACY") or "private",
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,  # AI voice-over
    },
}
media = MediaFileUpload(str(out / "short.mp4"), mimetype="video/mp4", chunksize=-1, resumable=True)
req = build("youtube", "v3", credentials=creds).videos().insert(part="snippet,status", body=body, media_body=media)
resp = None
while resp is None:
    _, resp = req.next_chunk()
print(f"Uploaded: https://youtube.com/shorts/{resp['id']} ({body['status']['privacyStatus']})")
