import os
import time
import json
import base64
import random
import asyncio
import subprocess
import requests
import edge_tts
from groq import Groq
from faster_whisper import WhisperModel
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CONCEPTS = [
    "In this town, every citizen has a glowing timer above their head, and if it hits zero you turn into a noob",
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
        "Rules: MUST start with the exact words 'In this town,'. Use short, urgent, fast-paced sentences like a TikTok ranter video. "
        "Feature a character (like Timmy or a noob) who breaks the rule and a crazy twist ending. "
        "Return ONLY JSON with keys: "
        "'title' (catchy under 55 chars with #Shorts #Roblox), "
        "'script' (spoken narration only), and "
        "'scenes' (list of 4 vivid text-to-video motion prompts showing blocky 3D Roblox-style characters running, reacting, or arguing in a colorful town)."
    )
    res = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}
    )
    return json.loads(res.choices[0].message.content)

def generate_agnes_clips(scenes):
    api_key = os.environ["AGNES_API_KEY"]
    domain = "apihub" + chr(46) + "agnes-ai" + chr(46) + "com"
    create_url = "https://" + domain + "/v1/videos"
    poll_url = "https://" + domain + "/agnesapi"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    clip_files = []

    for idx, scene in enumerate(scenes[:4]):
        prompt = f"3D blocky Roblox game animation style, {scene}, dynamic camera motion, vibrant colors"
        payload = {
            "model": "agnes-video-2.5-flash",
            "prompt": prompt,
            "mode": "text",
            "seconds": "6",
            "size": "720P",
            "aspect_ratio": "9:16"
        }

        job = None
        for attempt in range(1, 7):
            print(f"Requesting Agnes AI clip {idx+1}/4 (attempt {attempt}/6)...")
            r = requests.post(create_url, headers=headers, json=payload, timeout=30)
            if r.status_code in (200, 201, 202):
                job = r.json()
                break
            elif r.status_code in (429, 500, 502, 503, 504):
                print(f"Agnes queue busy ({r.status_code}), retrying in 20s...")
                time.sleep(20)
            else:
                raise RuntimeError(f"Agnes API error ({r.status_code}): {r.text}")

        if not job:
            # Fallback: generate a 6s animated zoom clip via Pollinations if Agnes queue stays full
            print(f"Agnes queue full for clip {idx+1}, using backup scene generator...")
            img_path = f"backup_{idx}.jpg"
            clip_path = f"agnes_clip_{idx}.mp4"
            p_url = "https://" + "image.pollinations.ai/prompt/" + requests.utils.quote(prompt) + f"?width=1080&height=1920&nologo=true&seed={random.randint(1,99999)}"
            img_res = requests.get(p_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
            if img_res.status_code == 200 and len(img_res.content) > 5000:
                with open(img_path, "wb") as f:
                    f.write(img_res.content)
            else:
                subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x1e90ff:s=1080x1920:d=1", "-frames:v", "1", img_path], check=True)
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-i", img_path,
                "-vf", "scale=1080:1920,zoompan=z='min(zoom+0.0015,1.25)':d=180:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30",
                "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip_path
            ], check=True)
            clip_files.append(clip_path)
            continue

        video_id = job.get("video_id") or job.get("id") or job.get("task_id")
        video_url = None
        for _ in range(60):
            time.sleep(10)
            status_res = requests.get(
                poll_url,
                params={"video_id": video_id, "model_name": "agnes-video-2.5-flash"},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=20
            ).json()
            state = str(status_res.get("status") or "").lower()
            print(f"Clip {idx+1} status: {state}")
            if state == "completed":
                video_url = status_res.get("url") or status_res.get("video_url")
                break
            elif state == "failed":
                raise RuntimeError(f"Agnes clip {idx+1} failed: {status_res}")

        if not video_url:
            raise TimeoutError(f"Agnes clip {idx+1} timed out waiting for video URL")

        out_clip = f"agnes_clip_{idx}.mp4"
        with open(out_clip, "wb") as f:
            f.write(requests.get(video_url, timeout=60).content)
        clip_files.append(out_clip)

    return clip_files

def make_tiktok_ranter_voice(text, out_file="voice.mp3"):
    tts_url = "https://" + "tiktok-tts.weilnet.workers.dev/api/generation"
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

def build_final_video(clip_files, audio_file="voice.mp3", ass_file="captions.ass", out_file="final.mp4"):
    # Normalize all Agnes clips to 1080x1920 30fps and stitch them seamlessly
    norm_clips = []
    for i, c in enumerate(clip_files):
        norm = f"norm_{i}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-i", c,
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", norm
        ], check=True)
        norm_clips.append(norm)

    with open("concat.txt", "w") as f:
        for nc in norm_clips:
            f.write(f"file '{nc}'\n")

    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "stitched.mp4"], check=True)

    # Combine stitched moving AI video + TikTok ranter audio + synced yellow word captions
    subprocess.run([
        "ffmpeg", "-y", "-stream_loop", "-1", "-i", "stitched.mp4",
        "-i", audio_file, "-shortest",
        "-vf", f"ass={ass_file}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", out_file
    ], check=True)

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
    clips = generate_agnes_clips(data["scenes"])
    make_tiktok_ranter_voice(data["script"])
    make_word_captions()
    build_final_video(clips)
    upload_youtube("final.mp4", data["title"])
    print("Uploaded real AI video Short:", data["title"])
