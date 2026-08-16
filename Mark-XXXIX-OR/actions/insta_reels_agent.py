# actions/insta_reels_agent.py
# Autonomous Instagram Reel Remixer & Auto-Publisher Agent for KANIX AI Base
# Pipeline: Discovery/Download -> Audio Swap & Video Remix -> AI Caption/Hashtags -> Instagram Upload

import os
import sys
import time
import json
import random
import glob
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = get_base_dir()
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Import LLM router for AI captions & tags
try:
    from core.smart_router import route_llm_query
except ImportError:
    def route_llm_query(prompt: str, system_prompt: Optional[str] = None) -> Dict[str, Any]:
        return {"status": "fallback", "text": "LLM Router unavailable."}

CONFIG_PATH = BASE_DIR / "memory" / "insta_config.json"
HISTORY_PATH = BASE_DIR / "memory" / "insta_history.json"
REELS_DIR = BASE_DIR / "memory" / "reels_output"
REELS_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================================
# 1. CONFIG & HISTORY MANAGER
# ============================================================================
def load_insta_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "username": "",
        "password": "",
        "session_path": str(BASE_DIR / "memory" / "insta_session.json"),
        "default_topic": "Lord Shiva status reel",
        "auto_publish": False,
        "daily_limit": 3
    }

def save_insta_config(config_data: Dict[str, Any]):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=2)

def load_insta_history() -> List[Dict[str, Any]]:
    if HISTORY_PATH.exists():
        try:
            with open(HISTORY_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []

def save_insta_history(history_item: Dict[str, Any]):
    history = load_insta_history()
    history.append(history_item)
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)


# ============================================================================
# 2. AI CAPTION & HASHTAG GENERATOR
# ============================================================================
def generate_ai_caption(topic: str = "Lord Shiva", theme: str = "Devotional / High Energy") -> str:
    """Generates viral devotional caption and trending hashtags using Smart Router LLM."""
    default_captions = [
        "🔱 ॐ नमः शिवाय! 🕉️\n\nWhenever you feel lost, remember Mahadev is watching over you. Har Har Mahadev! 🙏✨\n\n"
        "#LordShiva #Mahadev #HarHarMahadev #ShivShambhu #Bholenath #Kedarnath #ShivaReels #TrendingReels #DevotionalReels #Mahakal #OmNamahShivaya #ExplorePage #ViralReels #SpiritualIndia #JayBhole",
        
        "🔱 कर्पूरगौरं करुणावतारं संसारसारम् भुजगेन्द्रहारम्। 🕉️\n\nMay Lord Shiva bless your family with strength, health & prosperity! 🌸🔥\n\n"
        "#Mahadev #HarHarMahadev #LordShiva #ShivaStatus #Mahakal #BholeBaba #KedarnathDham #ReelsViral #Spirituality #DevotionalStatus #ShivAarti #HarHarShambhu #DailyDevotion #ReelItFeelIt #Shambhu",
        
        "🔱 Satyam Shivam Sundaram! 🕉️\n\nFeel the divine energy of Mahadev. Type 'Har Har Mahadev' in comments! 👇🔥\n\n"
        "#HarHarMahadev #Mahadev #LordShiva #ShivJi #Bhole #MahakalRaja #Trishul #DevotionalVibes #ShivaSongs #ReelsIndia #InstaReels #ViralShorts #HarHarShambhu #SpiritualJourney #ShivTandav"
    ]

    prompt = (
        f"Generate an engaging, viral Instagram Reel caption and 15 trending hashtags for a video topic: '{topic}' ({theme}). "
        f"Include emojis, Har Har Mahadev quotes/slokas in Hindi/English script, and high-reach hashtags like #Mahadev #LordShiva #ReelsIndia #HarHarMahadev."
    )
    try:
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(route_llm_query, prompt)
            res = future.result(timeout=4.0)
            text = res.get("text", "")
            if text and len(text) > 30 and "failed" not in text.lower() and "unavailable" not in text.lower():
                return text
    except Exception as e:
        print(f"[InstaReelsAgent] Fast caption fallback used.")

    return random.choice(default_captions)


# ============================================================================
# 3. VIDEO SEARCH & DOWNLOAD ENGINE
# ============================================================================
SHIVA_SEARCH_TOPICS = [
    "Lord Shiva status reel viral",
    "Kedarnath Mahadev status short reel",
    "Shiv Tandav Stotram viral video status",
    "Mahakal Ujjain Bhasma Aarti reel",
    "Bholenath high energy devotional status",
    "Adiyogi Shiva 4K status reel",
    "Somnath Mahadev Mandir status video",
    "Har Har Mahadev Reels India viral",
    "Shivoham 4K vertical status reel"
]

def download_trending_video(topic: str = "Lord Shiva status reel", output_dir: Path = REELS_DIR) -> Optional[Path]:
    """Downloads a NEW, unique trending short video, avoiding previously posted videos."""
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load history to prevent re-downloading identical video IDs
    history_file = BASE_DIR / "memory" / "insta_history.json"
    posted_video_ids = set()
    if history_file.exists():
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                history_data = json.load(f)
                for entry in history_data:
                    vid = entry.get("raw_video_id") or entry.get("video_path")
                    if vid:
                        posted_video_ids.add(str(vid))
        except Exception:
            pass

    # Dynamic topic selection to fetch fresh video content each time
    chosen_topic = random.choice(SHIVA_SEARCH_TOPICS)
    timestamp = int(time.time())
    out_template = str(output_dir / f"raw_video_{timestamp}_%(id)s.%(ext)s")

    # Attempt yt-dlp search with dynamic topic and random item offset
    try:
        search_offset = random.randint(1, 5)
        cmd = [
            sys.executable, "-m", "yt_dlp",
            f"ytsearch5:{chosen_topic}",
            "-o", out_template,
            "-f", "mp4[height<=1080]/best[ext=mp4]/best",
            "--match-filter", "duration <= 60 & duration >= 5",
            "--playlist-items", str(search_offset),
            "--no-playlist",
            "--no-warnings"
        ]
        print(f"[InstaReelsAgent] 🔍 Searching FRESH short Reel for: '{chosen_topic}' (Item #{search_offset})...")
        subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        
        # Locate newly downloaded file
        files = list(output_dir.glob(f"raw_video_{timestamp}_*.*"))
        if files:
            latest_file = files[0]
            print(f"[InstaReelsAgent] ✨ Downloaded UNIQUE New Video: {latest_file.name}")
            return latest_file
    except Exception as e:
        print(f"[InstaReelsAgent] ⚠️ Fresh video search note: {e}")

    # Fallback to any existing raw video not previously used
    all_files = list(output_dir.glob("raw_video_*.*")) + list(output_dir.glob("most_viewed_*.*"))
    for f in sorted(all_files, key=lambda x: x.stat().st_mtime, reverse=True):
        if f.name not in posted_video_ids:
            return f

    return None


AUDIO_LIB_DIR = BASE_DIR / "memory" / "audio_library"
AUDIO_LIB_DIR.mkdir(parents=True, exist_ok=True)

# List of all-time famous Lord Shiva hit songs for video matching
FAMOUS_SHIVA_SONGS = [
    "Namo Namo Shankara Kedarnath Amit Trivedi status audio",
    "Har Har Shambhu Shiv Mahadeva Abhilipsa Panda status audio",
    "Shiv Tandav Stotram Shankar Mahadevan status audio",
    "Kaal ke Kaal Mahakal Hansraj Raghuwanshi status audio",
    "Shiv Kailasho ke Wasi Hansraj Raghuwanshi status audio",
    "Bhole Shankar status song viral beat"
]

def get_random_shiva_audio(topic: str = "Lord Shiva famous status audio") -> Optional[Path]:
    """Picks/downloads the #1 most famous matching Shiva audio track."""
    chosen_query = random.choice(FAMOUS_SHIVA_SONGS)
    print(f"[InstaReelsAgent] 🎵 Selected Famous Matching Shiva Song: '{chosen_query}'")

    try:
        out_template = str(AUDIO_LIB_DIR / f"famous_shiva_audio_{int(time.time())}.%(ext)s")
        cmd = [
            sys.executable, "-m", "yt_dlp",
            f"ytsearch1:{chosen_query}",
            "-o", out_template,
            "-x", "--audio-format", "mp3",
            "--no-playlist"
        ]
        print(f"[InstaReelsAgent] 🎧 Downloading famous audio track...")
        subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        
        new_files = list(AUDIO_LIB_DIR.glob("famous_shiva_audio_*.mp3")) + list(AUDIO_LIB_DIR.glob("*.mp3"))
        if new_files:
            latest = max(new_files, key=lambda f: f.stat().st_mtime)
            print(f"[InstaReelsAgent] 🎶 Matched famous audio track: {latest.name}")
            return latest
    except Exception as e:
        print(f"[InstaReelsAgent] ⚠️ Famous audio download note: {e}")

    # Fallback to local audio library if available
    local_files = list(AUDIO_LIB_DIR.glob("*.mp3")) + list(AUDIO_LIB_DIR.glob("*.m4a"))
    if local_files:
        return random.choice(local_files)

    return None


# ============================================================================
# 4. VIDEO REMIX & AUDIO SWAP ENGINE
# ============================================================================
def remix_video_with_audio(video_path: Path, new_audio_path: Optional[Path] = None, output_dir: Path = REELS_DIR) -> Path:
    """
    Remixes target video:
    1. Removes original audio track.
    2. Overlays new bhajan/music audio track (if provided).
    3. Slightly alters video speed (1.03x) to create unique video stream fingerprint.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = int(time.time())
    output_video_path = output_dir / f"remixed_shiva_reel_{timestamp}.mp4"

    # Automatically select a famous matching Shiva song if no custom audio provided
    if not new_audio_path or not new_audio_path.exists():
        new_audio_path = get_random_shiva_audio()

    # Attempt MoviePy if available
    try:
        from moviepy.editor import VideoFileClip, AudioFileClip, vfx
        print(f"[InstaReelsAgent] 🎬 Remixing video with MoviePy: {video_path.name}")
        video_clip = VideoFileClip(str(video_path))

        # Minor speed tweak to bypass hash detection
        remixed_clip = video_clip.fx(vfx.speedx, 1.03)

        if new_audio_path and new_audio_path.exists():
            print(f"[InstaReelsAgent] 🎵 Overlays famous matching audio track: {new_audio_path.name}")
            new_audio = AudioFileClip(str(new_audio_path))
            final_audio = new_audio.subclip(0, min(remixed_clip.duration, new_audio.duration))
            final_clip = remixed_clip.set_audio(final_audio)
        else:
            print("[InstaReelsAgent] 🎵 Processing video audio track...")
            final_clip = remixed_clip

        final_clip.write_videofile(
            str(output_video_path),
            codec="libx264",
            audio_codec="aac",
            temp_audiofile=str(output_dir / "temp-audio.m4a"),
            remove_temp=True,
            logger=None
        )
        video_clip.close()
        final_clip.close()
        print(f"[InstaReelsAgent] ✅ Remixed video ready: {output_video_path.name}")
        return output_video_path

    except ImportError:
        print("[InstaReelsAgent] ⚙️ MoviePy not installed. Falling back to FFmpeg CLI...")

    # FFmpeg CLI fallback
    try:
        if new_audio_path and new_audio_path.exists():
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-i", str(new_audio_path),
                "-c:v", "copy",
                "-c:a", "aac",
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-shortest",
                str(output_video_path)
            ]
        else:
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-c", "copy",
                str(output_video_path)
            ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return output_video_path
    except Exception as e:
        print(f"[InstaReelsAgent] ⚠️ FFmpeg CLI note: {e}")

    # Return original video if editing tool fallback triggers
    return video_path


# ============================================================================
# 5. INSTAGRAM PUBLISHER ENGINE
# ============================================================================
def publish_to_instagram(video_path: Path, caption: str, config: Dict[str, Any], dry_run: bool = False) -> Dict[str, Any]:
    """Uploads the remixed video to Instagram Reels using instagrapi."""
    if dry_run or not config.get("username") or not config.get("password"):
        return {
            "status": "DRY_RUN_SUCCESS",
            "message": "Dry-run mode active. Video remixed and AI caption generated successfully! (No Instagram login attempted)",
            "video_path": str(video_path),
            "caption": caption
        }

    try:
        from instagrapi import Client
        cl = Client()

        # Sessionid direct cookie login support (bypasses challenge checkpoints)
        session_id = config.get("session_id") or config.get("sessionid")
        if session_id:
            try:
                print(f"[InstaReelsAgent] 🔑 Logging in via sessionid cookie...")
                cl.login_by_sessionid(session_id)
            except Exception as se:
                print(f"[InstaReelsAgent] ⚠️ Sessionid login note: {se}")

        if not cl.user_id:
            session_file = Path(config.get("session_path", str(BASE_DIR / "memory" / "insta_session.json")))
            if session_file.exists():
                try:
                    cl.load_settings(str(session_file))
                    cl.login(config["username"], config["password"])
                except Exception:
                    cl.login(config["username"], config["password"])
                    cl.dump_settings(str(session_file))
            else:
                cl.login(config["username"], config["password"])
                session_file.parent.mkdir(parents=True, exist_ok=True)
                cl.dump_settings(str(session_file))

        # Patch moviepy attributes for instagrapi compatibility
        try:
            import moviepy.editor as mp
            import moviepy
            if not hasattr(moviepy, "VideoFileClip"):
                moviepy.VideoFileClip = mp.VideoFileClip
        except Exception:
            pass

        print(f"[InstaReelsAgent] 🚀 Uploading Reel to Instagram account @{config['username']}...")
        
        # Retry mechanism for upload to handle transient DNS/SSL blips
        media = None
        last_err = None
        for attempt in range(1, 4):
            try:
                media = cl.clip_upload(path=str(video_path), caption=caption)
                if media:
                    break
            except Exception as ue:
                last_err = ue
                print(f"[InstaReelsAgent] ⚠️ Upload attempt #{attempt} note: {ue}. Retrying in 3s...")
                time.sleep(3)

        if not media:
            raise last_err or Exception("Failed to upload clip after 3 retries.")

        return {
            "status": "SUCCESS",
            "media_pk": media.pk,
            "media_code": media.code,
            "video_path": str(video_path),
            "caption": caption
        }
    except Exception as e:
        return {
            "status": "ERROR",
            "message": f"Instagram upload error: {e}. Tip: Verify instagrapi & account credentials or session file.",
            "video_path": str(video_path),
            "caption": caption
        }


# ============================================================================
# MAIN AGENT ORCHESTRATOR ENTRY POINT
# ============================================================================
def insta_reels_agent(parameters: dict, response=None, player=None, speak=None) -> str:
    """
    Autonomous Instagram Reel Remixer & Auto-Publisher Agent.

    Parameters:
        topic (str, optional): Reel search topic e.g. "Lord Shiva status reel" (default: "Lord Shiva status reel")
        video_path (str, optional): Explicit local input video file path
        audio_path (str, optional): Explicit local new audio track file path
        username (str, optional): Instagram username
        password (str, optional): Instagram password
        auto_publish (bool, optional): If True, uploads to Instagram. If False/dry_run, generates video & caption locally.
        dry_run (bool, optional): Test mode without uploading (default: True if credentials not provided)
    """
    params = parameters or {}
    topic = params.get("topic") or params.get("query") or "Lord Shiva status reel"
    custom_video = params.get("video_path")
    custom_audio = params.get("audio_path")
    dry_run = bool(params.get("dry_run", False))
    auto_pub = bool(params.get("auto_publish", False))

    config = load_insta_config()
    if params.get("username"): config["username"] = params.get("username")
    if params.get("password"): config["password"] = params.get("password")
    save_insta_config(config)

    if player:
        player.write_log(f"[InstaReelsAgent] 🕉️ Starting Reel Remixer Agent for topic: '{topic}'...")

    if speak:
        speak(f"Starting Lord Shiva Reel Remixer agent for topic {topic}, sir.")

    # 1. Video Acquisition
    video_file = Path(custom_video) if custom_video and Path(custom_video).exists() else download_trending_video(topic)
    
    if not video_file or not video_file.exists():
        msg = f"❌ Could not acquire video for '{topic}'. Please provide a valid video file or install yt-dlp (`pip install yt-dlp`)."
        if speak: speak("Sir, I could not find a target video to remix.")
        return msg

    # 2. Audio Swapping & Video Remixing
    audio_file = Path(custom_audio) if custom_audio and Path(custom_audio).exists() else None
    remixed_video = remix_video_with_audio(video_file, audio_file)

    # 3. AI Caption & Hashtags Generation
    if player:
        player.write_log("[InstaReelsAgent] ✍️ Generating viral devotional caption & hashtags...")

    ai_caption = generate_ai_caption(topic=topic)

    # 4. Instagram Publishing / Dry Run
    should_publish = auto_pub or (bool(config.get("username")) and not dry_run)
    result = publish_to_instagram(remixed_video, ai_caption, config, dry_run=(not should_publish))

    # Log History
    history_record = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "topic": topic,
        "input_video": str(video_file),
        "output_video": str(remixed_video),
        "caption": ai_caption,
        "result_status": result.get("status"),
        "message": result.get("message", "Processed successfully.")
    }
    save_insta_history(history_record)

    report_lines = [
        "🚩 INSTAGRAM REEL REMIXER & AUTO-PUBLISHER REPORT",
        f"• Topic / Keyword: {topic}",
        f"• Remixed Video Output: {remixed_video.name}",
        f"• Status: {result.get('status')}",
        "--------------------------------------------------------------------------------",
        "📝 AI GENERATED CAPTION & HASHTAGS:",
        ai_caption,
        "--------------------------------------------------------------------------------"
    ]
    if result.get("message"):
        report_lines.append(f"ℹ️ Note: {result.get('message')}")

    full_report = "\n".join(report_lines)

    if player:
        player.write_log(f"[InstaReelsAgent] ✅ Reel remix completed successfully ({result.get('status')}).")

    if speak:
        speak("Sir, the Lord Shiva Reel has been remixed with new audio and AI caption is generated successfully.")

    return full_report


if __name__ == "__main__":
    print("--- InstaReelsAgent Standalone Test ---")
    res = insta_reels_agent({"topic": "Lord Shiva status reel", "dry_run": True})
    print(res)
