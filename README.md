# sl-news-digest

- `digest.json`: English digest for the SL News Android widget (short summaries).
- `tamil-digest.json`: the same stories in Tamil, with longer summaries, for the Tamil YouTube channel.

Both are written three times a day (about 12 PM, 5 PM and 10 PM Colombo time) by a Claude scheduled task.

## Tamil YouTube Shorts

Every time `tamil-digest.json` changes, the **Tamil Short** GitHub Action (`.github/workflows/tamil-short.yml`):

1. reads every story in the digest (videos over 3 minutes upload as normal vertical videos, not Shorts),
2. makes a Tamil voice-over at 1.2x speed with the free Microsoft Edge neural voice `ta-LK-SaranyaNeural` (via `edge-tts`),
3. renders an animated 1080×1920 video (`video/make_short.py`, font: Mukta Malar, OFL),
4. keeps the MP4 for 7 days under the run's **Artifacts**, and
5. uploads it to YouTube as **private** if the YouTube secrets are set (`video/upload.py`).

You can also run it by hand: **Actions › Tamil Short › Run workflow**.

### One-time YouTube setup

1. Go to <https://console.cloud.google.com/>, create a project, and enable **YouTube Data API v3**.
2. **APIs & Services › OAuth consent screen**: user type *External*, add your own Google account as a test user,
   then click **Publish app** (in *Testing* mode Google expires the token after 7 days).
3. **Credentials › Create credentials › OAuth client ID** › *Desktop app*. Download the JSON as `video/client_secret.json`.
4. On your computer: `pip install google-auth-oauthlib` then `python video/get_token.py`, and sign in with the
   account that owns the channel.
5. In this repo: **Settings › Secrets and variables › Actions › New repository secret**, add `YT_CLIENT_ID`,
   `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN` from step 4. Do not commit `client_secret.json`.

**Private uploads:** Google keeps videos uploaded through the API **private** until the Cloud project passes
a free YouTube API compliance audit (<https://support.google.com/youtube/contact/yt_api_form>).
Until then, either apply for the audit or download the MP4 from the run's Artifacts and upload it in the YouTube app.
After the audit, set the repository variable `YT_PRIVACY` to `public` to publish automatically.

### Options (environment variables)

- `TTS_VOICE`: `ta-LK-SaranyaNeural` (female, default) or `ta-LK-KumarNeural` (male).
- `TTS_RATE`: speaking speed, default `+20%` (1.2x).

### Run it locally

```bash
pip install -r video/requirements.txt
python video/make_short.py tamil-digest.json out
```

On macOS, Tamil text shaping needs `brew install fribidi` and `DYLD_LIBRARY_PATH=/opt/homebrew/lib`.
