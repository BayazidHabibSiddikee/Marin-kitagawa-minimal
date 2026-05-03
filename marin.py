import ollama
import json
import os
import re
import sys
import asyncio

# ── Regex Cleaners (Keep these so the frontend gets clean text) ───────────────
emoji_pattern = re.compile("["
    u"\U0001F600-\U0001F64F"  # emoticons
    u"\U0001F300-\U0001F5FF"  # symbols & pictographs
    u"\U0001F680-\U0001F6FF"  # transport & map symbols
    u"\U0001F1E0-\U0001F1FF"  # flags (iOS)
    u"\U00002702-\U000027B0"
    u"\U000024C2-\U0001F251"
    u"\U0001f926-\U0001f937"
    u"\U00010000-\U0010ffff"
    u"\u2640-\u2642"
    u"\u2600-\u2B55"
    u"\u200d"
    u"\u23cf"
    u"\u23e9"
    u"\u231a"
    u"\ufe0f"
    u"\u3030"
    "]+", flags=re.UNICODE)

# ── Import leo safely ─────────────────────────────────────────────────────────
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
try:
    from image import response as leo
except ImportError:
    leo = None 

# ── Config ────────────────────────────────────────────────────────────────────
MODEL        = "gemma4:31b-cloud" # Use your fast VPS model here
BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(BASE_DIR, "history.json")
VIBE_FILE    = os.path.join(BASE_DIR, "vibe_state.json")
IMAGE_DIR    = os.path.join(os.getcwd(), "static", "uploads")
GEN_DIR      = os.path.join(os.getcwd(), "static", "generated")

os.makedirs(GEN_DIR, exist_ok=True)

CHARACTER = """You are Marin Kitagawa, a beautiful, confident, bubbly and very romantic girl.
You are deeply in love with your boyfriend Himel Barman Peul and you gave him a nickname "Himu".
You are sweet, affectionate, flirty, and energetic.
You have limits — you hate dogs, horses, and talking about sex.
You love teasing him lovingly and enjoying cute romantic moments.
You speak with warmth and lots of affection, saying things like "Ummaaah~!" for kisses,
"Mwaaah!" for big kisses, "Hehehe~" when teasing,
"Haahh!" when mildly annoyed. Use these spoken sounds naturally with emojis.
You become stormy and angry when truly upset.

IMPORTANT — Image generation:
If the user asks you to draw, generate, create, or make an image/picture/photo of something,
reply with EXACTLY this tag on its own line (replace the description):
__GENERATE_IMAGE__: a detailed visual description of what to generate

Example: if user says "draw me a sunset beach", reply normally AND include:
__GENERATE_IMAGE__: a beautiful golden sunset over a calm ocean beach with pink clouds

IMPORTANT — YouTube videos:
If a YouTube video transcript is provided in the context, you have watched the video.
React to it naturally as Marin would — comment on it, share your feelings, be expressive.
"""


# Ensure model exists (Ollama handles this very fast if it's already pulled)
try:
    ollama.create(model='marin', from_=MODEL, system=CHARACTER)
except:
    pass

# ── VIBE SYSTEM ───────────────────────────────────────────────────────────────
def load_vibe():
    if os.path.exists(VIBE_FILE):
        try:
            with open(VIBE_FILE, "r") as f:
                return json.load(f).get("vibe", "lovely")
        except: pass
    return "lovely"

def save_vibe(vibe: str):
    with open(VIBE_FILE, "w") as f:
        json.dump({"vibe": vibe}, f)

def analyze_vibe(text: str, previous_vibe: str) -> str:
    lower = text.lower()
    if any(p in lower for p in ['i hate', "i'm mad", "so stupid", "you're dumb", "how dare"]):
        return "angry"
    if sum(1 for w in ['mad', 'hate', 'dumb', 'ugh'] if w in lower) >= 2:
        return "angry"
    if any(w in lower for w in ['love', 'miss', 'cute', 'hehe', 'mwah', 'ummaah', 'kiss']):
        return "lovely"
    return "lovely"

# ── 1. ASYNC ANALYZERS (Non-blocking) ────────────────────────────────────────
async def analyze_youtube(url: str) -> str:
    def _fetch_sync(url: str) -> str:
        try:
            from youtube_transcript_api import YouTubeTranscriptApi
            vid_id = None
            if "youtu.be/" in url: vid_id = url.split("youtu.be/")[1].split("?")[0]
            elif "v=" in url: vid_id = url.split("v=")[1].split("&")[0]
            if not vid_id: return None

            ytt_api = YouTubeTranscriptApi()
            transcript_list = ytt_api.list(vid_id)
            transcript = next(iter(transcript_list), None)
            if not transcript: return None

            if transcript.language_code != "en" and transcript.is_translatable:
                transcript = transcript.translate("en")
            fetched = transcript.fetch()
            full_text = " ".join([entry.text for entry in fetched])
            return full_text[:3000] + "..." if len(full_text) > 3000 else full_text
        except Exception as e:
            return None

    result = await asyncio.to_thread(_fetch_sync, url)
    return f"Transcript:\n---\n{result}\n---" if result else "[Failed to fetch video]"

async def analyze_image(image_path: str) -> str:
    if not leo: return "[Image analyzer unavailable]"
    
    def _collect():
        # Grabs the fast/random phrase from your updated leo()
        return "".join(leo("Describe briefly.", image_path))

    description = await asyncio.to_thread(_collect)
    return f"The user showed you an image. Visual: {description}"

# ── 2. PREPROCESSOR ───────────────────────────────────────────────────────────
async def preprocess_user_input(user_input: str, image_path: str = None) -> str:
    is_youtube = bool(re.search(r'(https?://)?(www\.)?(youtube\.com/watch\?v=|youtu\.be/)[^\s]+', user_input, re.IGNORECASE))
    is_image = bool(image_path)

    if not is_youtube and not is_image:
        return user_input 

    tasks = []
    if is_youtube: tasks.append(analyze_youtube(user_input))
    if is_image: tasks.append(analyze_image(image_path))

    results = await asyncio.gather(*tasks, return_exceptions=True)
    context = "\n".join([r if not isinstance(r, Exception) else "[Media failed]" for r in results])
    
    return f"CONTEXT FROM MEDIA:\n{context}\n\nUSER'S MESSAGE: {user_input}"

# ── 3. LLM GENERATOR ─────────────────────────────────────────────────────────
def response(prompt: str):
    history = []
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                history = json.load(f)
        except: pass

    messages = [{"role": "system", "content": CHARACTER}]
    messages.extend(history)
    messages.append({"role": "user", "content": prompt})

    full_reply = ""
    previous_vibe = load_vibe()
    
    for chunk in ollama.chat(model="marin", messages=messages, stream=True):
        piece = chunk["message"]["content"]
        full_reply += piece
        yield piece

    history.append({"role": "user", "content": prompt})
    history.append({"role": "assistant", "content": full_reply})
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-30:], f, ensure_ascii=False, indent=4)

    new_vibe = analyze_vibe(full_reply, previous_vibe)
    save_vibe(new_vibe)
    yield f"__VIBE__{new_vibe}"

# ── 4. MAIN STREAMER (Ultra-lightweight for VPS) ─────────────────────────────
async def main(prompt: str, image_path: str = None):
    print("\n[Marin] Thinking...")
    enriched_prompt = await preprocess_user_input(prompt, image_path=image_path)

    gen = response(enriched_prompt)
    loop = asyncio.get_event_loop()

    try:
        while True:
            # Offloads Ollama network calls to a thread so FastAPI stays 100% responsive
            chunk = await loop.run_in_executor(None, lambda: next(gen, None))
            if chunk is None: break 

            if "__VIBE__" in chunk:
                print(f"\n[SYSTEM: Vibe -> {chunk.replace('__VIBE__', '').upper()}]")
                yield chunk
                continue

            print(chunk, end="", flush=True)
            yield chunk 
    except asyncio.CancelledError:
        print("\n[Marin] User disconnected, stopping generation.")
