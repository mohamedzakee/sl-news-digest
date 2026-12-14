"""Turns tamil-digest.json into a vertical Tamil news Short (short.mp4) plus meta.json for upload.

Usage: python video/make_short.py tamil-digest.json out/
"""
import asyncio
import json
import math
import os
import subprocess
import sys
import wave
from pathlib import Path

import edge_tts
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

W, H, FPS = 1080, 1920, 30
VOICE = os.environ.get("TTS_VOICE", "ta-LK-SaranyaNeural")  # or ta-LK-KumarNeural (male)
RATE = os.environ.get("TTS_RATE", "+5%")
MAX_SECONDS = 90  # ponytail: fixed budget; Shorts allow 3 min, but ~1 min keeps viewers watching
MAX_STORIES = 5
GAP = 0.35  # silence between segments, seconds
SR = 24000  # audio sample rate
LEFT, RIGHT = 70, 920  # keep clear of the Shorts buttons on the right
HEAD_STEP = 0.8  # headline line spacing; Mukta's line box is tall
FONTS = Path(__file__).parent / "fonts"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

SECTION_TA = {
    "Top stories": "முக்கியச் செய்திகள்",
    "Politics & Government": "அரசியல்",
    "Economy & Business": "பொருளாதாரம்",
    "Local / Crime & Courts": "உள்நாட்டுச் செய்திகள்",
    "Weather & Disasters": "வானிலை",
    "Sports": "விளையாட்டு",
    "International": "சர்வதேசம்",
}
ACCENT = (255, 196, 0)
RED = (230, 40, 55)
WHITE = (255, 255, 255)
SOFT = (190, 200, 225)


def font(weight, size):
    return ImageFont.truetype(str(FONTS / f"MuktaMalar-{weight}.ttf"), size, layout_engine=ImageFont.Layout.RAQM)


def edition(text):
    """'Mon 14 Dec 2026, 7:22 PM' -> Tamil edition name."""
    clock = text.split(", ")[-1]
    hour = int(clock.split(":")[0]) % 12 + (12 if clock.endswith("PM") else 0)
    return "மதியச் செய்திகள்" if hour < 15 else "மாலைச் செய்திகள்" if hour < 20 else "இரவுச் செய்திகள்"


# ---------- audio ----------

def tts(text, path):
    asyncio.run(edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path)))
    wav = path.with_suffix(".wav")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), str(wav)], check=True)
    with wave.open(str(wav)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def build_audio(digest, work):
    """Speaks intro, as many stories as fit in MAX_SECONDS, and outro. Returns (segments, samples)."""
    intro = f"வணக்கம். இது இலங்கைச் செய்திகளின் {edition(digest['generatedAtText'])}."
    outro = "மேலும் செய்திகளுக்கு எமது சேனலை subscribe செய்யுங்கள்."
    gap = np.zeros(int(GAP * SR), dtype=np.int16)
    parts, segs, t = [], [], 0.0

    def add(kind, text, data=None):
        nonlocal t
        pcm = tts(text, work / f"seg{len(segs)}.mp3")
        dur = len(pcm) / SR
        segs.append({"kind": kind, "start": t, "dur": dur, "data": data})
        parts.extend([pcm, gap])
        t += dur + GAP
        return dur

    add("intro", intro)
    for item in digest["items"][:MAX_STORIES]:
        pcm_start = len(parts)
        add("story", f"{item['headline']}. {item['summary']}", item)
        if t > MAX_SECONDS and len(segs) > 2:  # keep at least one story
            del parts[pcm_start:]
            t = segs.pop()["start"]
            break
    add("outro", outro)
    return segs, np.concatenate(parts)


# ---------- drawing ----------

def text_img(text, fnt, fill):
    left, top, right, bottom = fnt.getbbox(text)
    asc, desc = fnt.getmetrics()
    img = Image.new("RGBA", (right - left + 4, asc + desc + 8), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((2 - left, 4), text, font=fnt, fill=fill)
    return img


def wrap(text, fnt, width):
    lines, cur = [], ""
    for word in text.split():
        test = f"{cur} {word}".strip()
        if fnt.getlength(test) <= width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def chip(text, fnt, bg, fg=WHITE):
    t = text_img(text, fnt, fg)
    img = Image.new("RGBA", (t.width + 44, t.height + 8), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=img.height // 2, fill=bg)
    img.alpha_composite(t, (22, 4))
    return img


def fade(img, a):
    if a >= 1:
        return img
    arr = np.array(img)
    arr[..., 3] = (arr[..., 3] * max(a, 0)).astype(np.uint8)
    return Image.fromarray(arr)


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def background():
    """Dark gradient plus two soft colour blobs that drift during the video."""
    y = np.linspace(0, 1, H)[:, None, None]
    top, bottom = np.array([10, 18, 48]), np.array([38, 8, 52])
    grad = (top * (1 - y) + bottom * y).repeat(W, axis=1).astype(np.uint8)
    base = Image.fromarray(grad).convert("RGBA")

    def blob(color, r):
        b = Image.new("RGBA", (r * 2, r * 2), (0, 0, 0, 0))
        ImageDraw.Draw(b).ellipse((r // 2, r // 2, r * 3 // 2, r * 3 // 2), fill=color + (120,))
        return b.filter(ImageFilter.GaussianBlur(r // 4))

    return base, blob((0, 170, 200), 420), blob((220, 40, 120), 380)


def story_layers(item, idx, total):
    width = RIGHT - LEFT
    top = [chip(SECTION_TA.get(item["section"], item["section"]), font("Bold", 38), RED),
           text_img(f"{idx}/{total}", font("Bold", 38), SOFT)]
    for hsize, ssize in [(80, 54), (74, 50), (68, 46), (62, 42), (56, 38)]:  # shrink until it fits
        hf, sf = font("ExtraBold", hsize), font("Regular", ssize)
        head = [text_img(line, hf, WHITE) for line in wrap(item["headline"], hf, width)]
        body = [text_img(line, sf, WHITE) for line in wrap(item["summary"], sf, width)]
        height = sum(int(i.height * HEAD_STEP) for i in head) + 40 + sum(int(i.height * 1.08) for i in body)
        if height < 1100:
            break
    src = text_img("மூலம்: " + " · ".join(item["sources"]), font("Regular", 32), SOFT)
    return {"top": top, "head": head, "body": body, "src": src}


def render(digest, segs, total_dur, out_path, audio_path):
    base, blob1, blob2 = background()
    brand = text_img("இலங்கைச் செய்திகள்", font("ExtraBold", 54), WHITE)
    sub = text_img(f"{edition(digest['generatedAtText'])} · {digest['generatedAtText']}", font("Regular", 32), SOFT)
    stories = [s for s in segs if s["kind"] == "story"]
    for n, s in enumerate(stories, 1):
        s["layers"] = story_layers(s["data"], n, len(stories))
    intro_title = [text_img(t, font("ExtraBold", 120), WHITE) for t in ("இலங்கைச்", "செய்திகள்")]
    intro_sub = text_img(edition(digest["generatedAtText"]), font("Bold", 56), ACCENT)
    subscribe = chip("SUBSCRIBE", font("ExtraBold", 64), RED)
    outro_txt = text_img("மேலும் செய்திகளுக்கு", font("Bold", 56), WHITE)

    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", str(audio_path), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out_path)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(int(total_dur * FPS)):
        t = f / FPS
        frame = base.copy()
        frame.alpha_composite(blob1, (int(-200 + 260 * math.sin(t * 0.35)), int(150 + 220 * math.cos(t * 0.27))))
        frame.alpha_composite(blob2, (int(500 + 200 * math.cos(t * 0.3)), int(1100 + 260 * math.sin(t * 0.22))))
        seg = next((s for s in reversed(segs) if t >= s["start"]), segs[0])
        u = t - seg["start"]
        out_a = 1 - ease((u - seg["dur"]) / GAP)  # fade out during the gap after each segment

        if seg["kind"] == "intro":
            for i, img in enumerate(intro_title):
                a = ease((u - 0.15 * i) / 0.5)
                frame.alpha_composite(fade(img, a * out_a), ((W - img.width) // 2, int(640 + i * 150 + 60 * (1 - a))))
            a = ease((u - 0.5) / 0.5)
            frame.alpha_composite(fade(intro_sub, a * out_a), ((W - intro_sub.width) // 2, 980))
        elif seg["kind"] == "outro":
            a = ease(u / 0.5)
            frame.alpha_composite(fade(outro_txt, a), ((W - outro_txt.width) // 2, 760))
            scale = 1 + 0.06 * math.sin(u * 6)
            s = subscribe.resize((int(subscribe.width * scale), int(subscribe.height * scale)))
            frame.alpha_composite(fade(s, a), ((W - s.width) // 2, 880 - (s.height - subscribe.height) // 2))
        else:
            L = seg["layers"]
            frame.alpha_composite(fade(brand, out_a), (LEFT, 150))
            frame.alpha_composite(fade(sub, out_a), (LEFT, 225))
            a = ease(u / 0.45)
            x = LEFT
            for img in L["top"]:
                frame.alpha_composite(fade(img, a * out_a), (x, int(330 + 40 * (1 - a))))
                x += img.width + 24
            y = 420
            for i, img in enumerate(L["head"]):
                a = ease((u - 0.1 - 0.08 * i) / 0.45)
                frame.alpha_composite(fade(img, a * out_a), (LEFT + int(60 * (1 - a)), y))
                y += int(img.height * HEAD_STEP)
            draw = ImageDraw.Draw(frame)
            draw.rectangle((LEFT, y + 12, LEFT + int(160 * ease((u - 0.4) / 0.5)), y + 20), fill=ACCENT)
            y += 40
            # Reveal summary lines roughly in step with the voice
            speak = seg["dur"] * 0.9
            for i, img in enumerate(L["body"]):
                at = 0.6 + speak * i / max(len(L["body"]), 1)
                a = ease((u - at) / 0.35)
                frame.alpha_composite(fade(img, a * out_a), (LEFT, y + int(20 * (1 - a))))
                y += int(img.height * 1.08)
            frame.alpha_composite(fade(L["src"], out_a), (LEFT, 1560))
            draw.rectangle((LEFT, 1620, RIGHT, 1628), fill=(255, 255, 255, 50))
            draw.rectangle((LEFT, 1620, LEFT + int((RIGHT - LEFT) * min(u / seg["dur"], 1)), 1628), fill=ACCENT)
        ff.stdin.write(frame.convert("RGB").tobytes())
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg failed")


def meta(digest, segs):
    items = [s["data"] for s in segs if s["kind"] == "story"]
    title = f"{items[0]['headline']} | இலங்கைச் செய்திகள் #Shorts"
    if len(title) > 100:
        title = items[0]["headline"][:100 - len(" #Shorts") - 1] + "… #Shorts"
    lines = [f"{edition(digest['generatedAtText'])} · {digest['generatedAtText']}", ""]
    for it in items:
        lines += [f"▶ {it['headline']}", it["summary"], f"மூலம்: {', '.join(it['sources'])} — {it['url']}", ""]
    lines += ["செய்திகள் Newswire, Daily News, Newsfirst, Daily Mirror ஆகிய தளங்களிலிருந்து சுருக்கப்பட்டவை.",
              "#இலங்கை #SriLanka #TamilNews #இலங்கைச்செய்திகள்"]
    return {"title": title, "description": "\n".join(lines)[:4900],
            "tags": ["இலங்கை செய்திகள்", "Sri Lanka news", "Tamil news", "இலங்கைச் செய்திகள்", "Shorts"]}


def main():
    if not features.check("raqm"):
        sys.exit("Pillow has no raqm text shaping: Tamil would render wrongly. Install libraqm/fribidi.")
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    work.mkdir(exist_ok=True)
    digest = json.loads(src.read_text(encoding="utf-8"))
    segs, pcm = build_audio(digest, work)
    audio = work / "voice.wav"
    with wave.open(str(audio), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR), w.writeframes(pcm.tobytes())
    total = len(pcm) / SR
    render(digest, segs, total, out / "short.mp4", audio)
    (out / "meta.json").write_text(json.dumps(meta(digest, segs), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"short.mp4: {total:.1f}s, {sum(s['kind'] == 'story' for s in segs)} stories")


if __name__ == "__main__":
    main()
