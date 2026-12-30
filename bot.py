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
from PIL import Image
from groq import Groq
from faster_whisper import WhisperModel
from playwright.sync_api import sync_playwright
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
        "Rules: MUST start with the exact words 'In this town,'. Use short, urgent, fast-paced sentences like a TikTok ranter video. "
        "Feature a character (like Timmy or a noob) who breaks the rule and a crazy twist ending. "
        "Return ONLY JSON with keys: "
        "'title' (catchy under 55 chars with #Shorts #Roblox), "
        "'hook_banner' (short 4-6 word top header in ALL CAPS), "
        "'script' (spoken narration only), and "
        "'scenes' (list of 4 short visual prompts describing each story beat in Roblox 3D game style)."
    )
    res = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}
    )
    return json.loads(res.choices[0].message.content)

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

def get_word_timings(audio_file="voice.mp3"):
    model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
    segments, info = model.transcribe(audio_file, word_timestamps=True)
    words = []
    for seg in segments:
        for w in seg.words:
            words.append({
                "word": w.word.strip().upper(),
                "start": round(w.start, 3),
                "end": round(w.end, 3)
            })
    return words, info.duration

def get_ai_backgrounds_base64(scenes):
    b64_imgs = []
    base_url = "https://" + "image.pollinations.ai/prompt/"
    for idx, scene in enumerate(scenes[:4]):
        full_prompt = f"Roblox game screenshot style, {scene}, vibrant colors, 3d blocky world"
        encoded = urllib.parse.quote(full_prompt)
        url = f"{base_url}{encoded}?width=1080&height=1920&nologo=true&model=flux&seed={random.randint(1, 99999)}"
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
            if r.status_code == 200 and r.headers.get("Content-Type", "").startswith("image/") and len(r.content) > 5000:
                b64 = base64.b64encode(r.content).decode("utf-8")
                b64_imgs.append(f"data:image/jpeg;base64,{b64}")
        except Exception as e:
            print(f"Scene {idx} skipped:", e)
    return b64_imgs

def get_characters_base64():
    b64_chars = []
    for idx, path in enumerate(glob.glob("characters/*")):
        try:
            clean_path = f"clean_char_{idx}.png"
            Image.open(path).convert("RGBA").save(clean_path, "PNG")
            with open(clean_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
                b64_chars.append(f"data:image/png;base64,{b64}")
        except Exception as e:
            print(f"Skipping invalid character {path}:", e)
    return b64_chars
def render_animated_html_video(words, duration, hook_banner, bg_list, char_list, audio_file="voice.mp3", out_file="final.mp4"):
    html_content = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px; height: 1920px; overflow: hidden;
    background: linear-gradient(135deg, #0f2027, #203a43, #2c5364);
    font-family: 'Impact', 'Arial Black', sans-serif;
    position: relative;
  }}
  #bg-layer {{
    position: absolute; inset: 0;
    background-size: cover; background-position: center;
    animation: kenburns 8s ease-in-out infinite alternate;
    filter: brightness(0.72);
  }}
  @keyframes kenburns {{
    0% {{ transform: scale(1.0) translate(0px, 0px); }}
    100% {{ transform: scale(1.18) translate(-15px, -20px); }}
  }}
  #top-banner {{
    position: absolute; top: 110px; left: 50%; transform: translateX(-50%);
    background: #ff2a5f; color: #fff; padding: 22px 44px;
    border-radius: 24px; border: 6px solid #fff;
    font-size: 48px; letter-spacing: 2px; text-align: center;
    box-shadow: 0 14px 35px rgba(0,0,0,0.65);
    width: 86%; z-index: 10;
    animation: pulseBanner 1.8s infinite ease-in-out;
  }}
  @keyframes pulseBanner {{
    0%, 100% {{ transform: translateX(-50%) scale(1); }}
    50% {{ transform: translateX(-50%) scale(1.04); }}
  }}
  #caption-box {{
    position: absolute; top: 44%; left: 50%;
    transform: translate(-50%, -50%);
    width: 92%; text-align: center; z-index: 20;
  }}
  .pop-word {{
    display: inline-block;
    font-size: 115px; font-weight: 900;
    color: #ffe600;
    text-shadow: -6px -6px 0 #000, 6px -6px 0 #000, -6px 6px 0 #000, 6px 6px 0 #000, 0 16px 25px rgba(0,0,0,0.85);
    animation: popIn 0.14s cubic-bezier(0.17, 0.89, 0.32, 1.49) forwards;
  }}
  @keyframes popIn {{
    0% {{ transform: scale(0.45) rotate(-4deg); opacity: 0.2; }}
    100% {{ transform: scale(1.05) rotate(0deg); opacity: 1; }}
  }}
  #character-img {{
    position: absolute; bottom: -20px; left: 50%;
    transform: translateX(-50%);
    height: 760px; object-fit: contain; z-index: 15;
    filter: drop-shadow(0 15px 30px rgba(0,0,0,0.85));
    animation: charBounce 0.65s infinite alternate ease-in-out;
  }}
  @keyframes charBounce {{
    0% {{ transform: translateX(-50%) translateY(0px) rotate(-1.5deg); }}
    100% {{ transform: translateX(-50%) translateY(-22px) rotate(1.5deg); }}
  }}
  #progress-bar {{
    position: absolute; bottom: 0; left: 0; height: 18px;
    background: #00f2fe; width: 0%; z-index: 30;
  }}
</style>
</head>
<body>
  <div id="bg-layer"></div>
  <div id="top-banner">{hook_banner}</div>
  <div id="caption-box"><span id="word-span" class="pop-word">IN THIS TOWN...</span></div>
  <img id="character-img" src="" style="display:none;" />
  <div id="progress-bar"></div>

  <script>
    const words = {json.dumps(words)};
    const bgs = {json.dumps(bg_list)};
    const chars = {json.dumps(char_list)};
    const totalDur = {duration};

    const bgEl = document.getElementById('bg-layer');
    const wordEl = document.getElementById('word-span');
    const charEl = document.getElementById('character-img');
    const progEl = document.getElementById('progress-bar');

    if (bgs.length > 0) bgEl.style.backgroundImage = `url(${{bgs[0]}})`;
    if (chars.length > 0) {{
      charEl.src = chars[0];
      charEl.style.display = 'block';
    }}

    let lastWordIdx = -1;
    let lastBgIdx = -1;
    let lastCharIdx = -1;
    const startTime = performance.now();

    function tick() {{
      const elapsed = (performance.now() - startTime) / 1000;
      progEl.style.width = Math.min((elapsed / totalDur) * 100, 100) + '%';

      if (bgs.length > 0) {{
        const bgIdx = Math.floor(elapsed / 6) % bgs.length;
        if (bgIdx !== lastBgIdx) {{
          bgEl.style.backgroundImage = `url(${{bgs[bgIdx]}})`;
          lastBgIdx = bgIdx;
        }}
      }}

      if (chars.length > 0) {{
        const charIdx = Math.floor(elapsed / 3.5) % chars.length;
        if (charIdx !== lastCharIdx) {{
          charEl.src = chars[charIdx];
          lastCharIdx = charIdx;
        }}
      }}

      const wIdx = words.findIndex(w => elapsed >= w.start && elapsed <= w.end + 0.12);
      if (wIdx !== -1 && wIdx !== lastWordIdx) {{
        wordEl.textContent = words[wIdx].word;
        wordEl.classList.remove('pop-word');
        void wordEl.offsetWidth;
        wordEl.classList.add('pop-word');
        lastWordIdx = wIdx;
      }}

      if (elapsed < totalDur + 0.5) requestAnimationFrame(tick);
    }}
    requestAnimationFrame(tick);
  </script>
</body>
</html>"""

    with open("scene.html", "w", encoding="utf-8") as f:
        f.write(html_content)

    os.makedirs("video_rec", exist_ok=True)
    local_uri = "file:" + "//" + os.path.abspath("scene.html")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1080, "height": 1920},
            record_video_dir="video_rec",
            record_video_size={"width": 1080, "height": 1920}
        )
        page = context.new_page()
        page.goto(local_uri)
        page.wait_for_timeout(int((duration + 0.6) * 1000))
        raw_webm = page.video.path()
        context.close()
        browser.close()

    subprocess.run([
        "ffmpeg", "-y", "-i", raw_webm, "-i", audio_file,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-shortest", out_file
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
    make_tiktok_ranter_voice(data["script"])
    words, duration = get_word_timings()
    bgs = get_ai_backgrounds_base64(data["scenes"])
    chars = get_characters_base64()
    render_animated_html_video(words, duration, data["hook_banner"], bgs, chars)
    upload_youtube("final.mp4", data["title"])
    print("Uploaded animated Short:", data["title"])
