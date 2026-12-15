# sl-news-digest

- `digest.json`: English digest for the SL News Android widget (short summaries), written about
  12 PM, 5 PM and 10 PM Colombo time by the "SL News Digest" Claude scheduled task.
- `tamil-digest.json`: Tamil digest with longer summaries, written about 12 PM and 7 PM Colombo time
  by the "SL Tamil Digest" Claude scheduled task.

When `tamil-digest.json` changes, the **Start Tamil video** workflow signals the private video repo to
make that edition's video straight away (uses the `VIDEO_DISPATCH_TOKEN` secret).
