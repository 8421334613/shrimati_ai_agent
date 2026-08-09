# actions/content_agent.py
# Social Media & Content Planner Agent for KANIX AI Base

import sys
import re
from pathlib import Path
from core.smart_router import route_llm_query

CONTENT_DIR = Path.home() / "Desktop" / "JarvisContent"

PROMPTS = {
    "youtube_script": """You are an elite YouTube Creator & Scriptwriter.
Create a complete, high-retention YouTube video script on the topic: '{topic}'
Tone: {tone}

Format:
# 🎥 YOUTUBE SCRIPT: {topic}

## 📌 Title Options (3 High-CTR Titles):
1. ...
2. ...
3. ...

## ⚡ HOOK (0:00 - 0:15):
[Visual/Audio Instructions]
Script content...

## 🎬 INTRO (0:15 - 0:45):
...

## 💡 MAIN BODY (Key Points):
- Point 1: ...
- Point 2: ...
- Point 3: ...

## 🚀 OUTRO & CALL TO ACTION:
...

## 🏷️ TAGS & KEYWORDS:
#tag1 #tag2 #tag3
""",

    "linkedin_post": """You are a top 1% LinkedIn Content Strategist.
Create a viral, high-engagement LinkedIn post on the topic: '{topic}'
Tone: {tone}

Format:
# 💼 LINKEDIN POST: {topic}

[Attention-grabbing Hook Line]

[1-2 Line Spaced Story/Insight Points]

[Key Takeaways bullet points]

[Engaging Question / Call To Action]

#Hashtag1 #Hashtag2 #Hashtag3 #Hashtag4
""",

    "email_draft": """You are an expert Copywriter.
Draft a high-converting, professional email on the topic: '{topic}'
Tone: {tone}

Format:
# 📧 EMAIL DRAFT: {topic}

Subject: [Catchy Subject Line]

Dear [Name],

[Opening Hook]

[Main Value Proposition / Body]

[Call to Action]

Best regards,
[Sender Name]
"""
}

def content_agent(parameters: dict, player=None, speak=None) -> str:
    """
    Generates structured YouTube scripts, LinkedIn posts, and email drafts.

    Parameters:
        type (str): youtube_script | linkedin_post | email_draft (default: linkedin_post)
        topic (str): The subject or topic of the content
        tone (str, optional): Professional, Engaging, Casual, Urgent, Energetic (default: Engaging)
        save (bool, optional): Save content to Desktop/JarvisContent (default: true)
    """
    params = parameters or {}
    content_type = params.get("type", "linkedin_post").strip().lower()
    topic = params.get("topic", "").strip()
    tone = params.get("tone", "Engaging").strip()
    should_save = bool(params.get("save", True))

    if not topic:
        return "Please specify the topic or idea for content creation, sir."

    # Standardize content_type key
    if "youtube" in content_type or "script" in content_type:
        key = "youtube_script"
    elif "linkedin" in content_type or "post" in content_type:
        key = "linkedin_post"
    elif "email" in content_type or "draft" in content_type:
        key = "email_draft"
    else:
        key = "linkedin_post"

    print(f"[ContentAgent] ✍️ Generating {key} for topic: '{topic}' (Tone: {tone})")
    if player:
        player.write_log(f"[ContentAgent] Drafting {key} on '{topic[:30]}'...")

    prompt_template = PROMPTS.get(key, PROMPTS["linkedin_post"])
    user_prompt = prompt_template.format(topic=topic, tone=tone)

    res = route_llm_query(user_prompt, system_prompt="You are a professional AI Content Creator. Generate structured, publish-ready content.")
    content_text = res.get("text", "")

    if not content_text:
        return "Could not generate content at this time."

    saved_msg = ""
    if should_save:
        try:
            CONTENT_DIR.mkdir(parents=True, exist_ok=True)
            safe_name = re.sub(r"[^\w\-]", "_", topic[:25]).lower()
            file_name = f"{key}_{safe_name}.md"
            file_path = CONTENT_DIR / file_name
            file_path.write_text(content_text, encoding="utf-8")
            saved_msg = f"\n\n💾 Content saved to: {file_path}"
            print(f"[ContentAgent] 💾 Saved to {file_path}")
        except Exception as e:
            print(f"[ContentAgent] Save error: {e}")

    if speak:
        speak(f"Sir, I have drafted your {key.replace('_', ' ')} on {topic}.")

    return content_text + saved_msg
