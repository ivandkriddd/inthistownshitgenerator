import os
import json
import glob
import base64
import random
import asyncio
import urllib.parse
import subprocess
import requests
import edge_tts
from groq import Groq
from faster_whisper import WhisperModel
from PIL import Image
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CONCEPTS = [
    "In this town, every citizen has a timer above their head, and if it hits zero you turn into a noob",
    "In this town, you only get 50 words to speak per day, and saying one extra word gets you banned",
    "In this town, lying makes your Roblox head grow twice as big",
    "In this town, the mayor spins a wheel every morning to ban one everyday object, and today it landed on jumping",
    "In this town, everyone's net worth floats above their head, and broke people aren't allowed inside Brookhaven",
    "In this town, you have to wear a mask showing your exact mood, and smiling in public is illegal"
]

def generate_script():
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    seed = random.choice(CONCEPTS)
    prompt = (
        f"Write a viral 24-second Roblox 'In this town' YouTube Shorts story (65 to 75 words) based on: '{seed}'. "
        "Rules: MUST start with 'In this town,'. Short, urgent, fast-paced sentences like a TikTok ranter video. "
        "Feature a character (like Timmy or a noob) who breaks the rule and a crazy twist ending. "
        "Return ONLY JSON with keys: "
        "'title' (catchy under 55 chars with #Shorts #Roblox), "
        "'script' (spoken narration only), and "
        "'scenes' (a list of exactly 4 short visual prompts describing each part of the story in Roblox 3D game style)."
    )
    res = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}
    )
    return json.loads(res.choices[0].message.content)

def generate_ai_backgrounds(scenes):
    img_files = []
    base_url = "https://image.pollinations" + ".ai/prompt/"
    for idx, scene in enumerate(scenes[:4]):
        full_prompt = f"Roblox game screenshot style, {scene}, vibrant colors, 3d blocky world"
        encoded = urllib.parse.quote(full_prompt)
        url = f"{base_url}{encoded}?width=1080&height=1920&nologo=true&model=flux&seed={random.randint(1, 99999)}"
        out_path = f"scene_{idx}.jpg"
        saved = False
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
            if r.status_code == 200 and r.headers.get("Content-Type", "").startswith("image/") and len(r.content) > 5000:
                with open(out_path, "wb") as f:
                    f.write(r.content)
                saved = True
        except Exception as e:
            print(f"Scene {idx} download failed:", e)

        if not saved:
            # Fallback: generate a colorful 1080x1920 gradient frame via FFmpeg so it never fails
            colors = ["0x1e90ff", "0x2ed573", "0xff4757", "0xffa502"]
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", f"color=c={colors[idx % len(colors)]}:s=1080x1920:d=1",
                "-frames:v", "1", out_path
            ], check=True)
        img_files.append(out_path)
    return img_files

def make_tiktok_ranter_voice(text, out_file="voice.mp3"):
    tts_url = "https://tiktok-tts.weilnet" + ".workers.dev/api/generation"
    chunks = [text[i:i+250] for i in range(0, len(text), 250)]
    audio_bytes = b""
    try:
        for chunk in chunks:
            r = requests.post(tts_url, json={"text": chunk, "voice": "en_us_006"}, timeout=15)
            data = r.json().get("data")
            if not data:
                raise ValueError("Empty TTS response")
            audio_bytes += base64.b64decode(data)
        with open(out_file, "wb") as f:
            f.write(audio_bytes)
    except Exception:
        async def _fallback():
            comm = edge_tts.Communicate(text, "en-US-BrianNeural", rate="+22%", pitch="+5Hz")
            await comm.save(out_file)
        asyncio.run(_fallback())

def make_word_captions(audio_file="voice.mp3", ass_file="captions.ass"):
    model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio_file, word_timestamps=True)
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial Black,95,&H0000FFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,8,0,5,40,40,40,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    def fmt(t):
        h, m, s = int(t // 3600), int((t % 3600) // 60), t % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    lines = [header]
    for seg in segments:
        for w in seg.words:
            word = w.word.strip().upper()
            lines.append(f"Dialogue: 0,{fmt(w.start)},{fmt(w.end)},Default,,0,0,0,,{word}\n")
    with open(ass_file, "w", encoding="utf-8") as f:
        f.writelines(lines)

def build_video(scene_imgs, audio_file="voice.mp3", ass_file="captions.ass", out_file="final.mp4"):
    # Create a 7-second smooth zoom clip for each AI scene and stitch them into bg.mp4
    clip_paths = []
    for i, img in enumerate(scene_imgs):
        clip = f"clip_{i}.mp4"
        cmd_clip = [
            "ffmpeg", "-y", "-loop", "1", "-i", img,
            "-vf", "scale=1080:1920,zoompan=z='min(zoom+0.0015,1.25)':d=210:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30",
            "-t", "7", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip
        ]
        subprocess.run(cmd_clip, check=True)
        clip_paths.append(clip)

    with open("concat.txt", "w") as f:
        for c in clip_paths:
            f.write(f"file '{c}'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "bg.mp4"], check=True)

    raw_chars = glob.glob("characters/*")
    chars = []
    for idx, c in enumerate(raw_chars):
        try:
            clean_path = f"clean_char_{idx}.png"
            Image.open(c).convert("RGBA").save(clean_path, "PNG")
            chars.append(clean_path)
        except Exception as e:
            print(f"Skipping invalid character file {c}:", e)

    if len(chars) >= 2:
        selected = random.sample(chars, min(len(chars), 3))
        inputs = ["-y", "-stream_loop", "-1", "-i", "bg.mp4"]
        for c in selected:
            inputs.extend(["-loop", "1", "-i", c])
        inputs.extend(["-i", audio_file])

        audio_idx = len(selected) + 1
        fc = ["[0:v]copy[v0]"]
        for i in range(len(selected)):
            in_idx = i + 1
            fc.append(f"[{in_idx}:v]scale=680:-1[ch{i}]")
            enable_expr = f"eq(mod(floor(t/4),{len(selected)}),{i})"
            fc.append(f"[v{i}][ch{i}]overlay=(W-w)/2:H-h+30:enable='{enable_expr}'[v{i+1}]")
        fc.append(f"[v{len(selected)}]ass={ass_file}[outv]")

        cmd = [
            "ffmpeg", *inputs, "-filter_complex", ";".join(fc),
            "-map", "[outv]", "-map", f"{audio_idx}:a",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", out_file
        ]
    elif len(chars) == 1:
        fc = f"[1:v]scale=680:-1[ch];[0:v][ch]overlay=(W-w)/2:H-h+30,ass={ass_file}[outv]"
        cmd = [
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", "bg.mp4",
            "-loop", "1", "-i", chars[0], "-i", audio_file,
            "-filter_complex", fc, "-map", "[outv]", "-map", "2:a",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", out_file
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", "bg.mp4",
            "-i", audio_file, "-shortest", "-vf", f"ass={ass_file}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", out_file
        ]
    subprocess.run(cmd, check=True)

def upload_youtube(video_file, title):
    creds = Credentials.from_authorized_user_info(json.loads(os.environ["YOUTUBE_TOKEN_JSON"]))
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title,
            "description": f"{title}\n\n#Shorts #Roblox #InThisTown",
            "categoryId": "20"
        },
        "status": {"privacyStatus": "public"}
    }
    media = MediaFileUpload(video_file, chunksize=-1, resumable=True)
    youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()

if __name__ == "__main__":
    data = generate_script()
    imgs = generate_ai_backgrounds(data["scenes"])
    make_tiktok_ranter_voice(data["script"])
    make_word_captions()
    build_video(imgs)
    upload_youtube("final.mp4", data["title"])
    print("Uploaded:", data["title"])
