import os
import json
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="YouTube Helper", page_icon="🎬")

# ---------- API key (works on your PC and online) ----------
api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    try:
        api_key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
client = genai.Client(api_key=api_key)
MODEL = "gemini-3.5-flash-lite"

import time

MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]  # first one, then backup


def ask_ai(prompt):
    """Try each model a few times, because Google is sometimes busy (503)."""
    last_error = None
    for model in MODELS:
        for attempt in range(3):
            try:
                response = client.models.generate_content(model=model, contents=prompt)
                return response.text
            except Exception as e:
                last_error = e
                text = str(e)
                if "503" in text or "429" in text or "UNAVAILABLE" in text:
                    time.sleep(2 * (attempt + 1))  # wait 2s, 4s, 6s
                    continue
                break  # another kind of error (like model not found): try the next model
    raise last_error

# ---------- English base text (translated automatically) ----------
BASE = {
    "title": "YouTube Helper",
    "intro": "Write your video topic and get titles, thumbnail text, hooks, a description, tags and hashtags.",
    "topic": "Video topic",
    "placeholder": "Example: Story of Krishna",
    "type": "Video type",
    "types": ["Shorts", "Long video", "Devotional", "Story", "Funny"],
    "tone": "Tone",
    "tones": ["Emotional", "Mysterious", "Exciting", "Funny", "Calm"],
    "channel": "Your channel name (optional)",
    "channel_ph": "Example: Darkside Edits",
    "button": "Generate",
    "warn": "Please write a topic first.",
    "wait": "Writing...",
    "error": "Something went wrong. Please try again later.",
}
LIST_KEYS = ("types", "tones")


@st.cache_resource
def ui_cache():
    """Saves finished translations (failures are NOT saved, so they can retry)."""
    return {}


def is_valid(data):
    if not isinstance(data, dict) or not all(k in data for k in BASE):
        return False
    return all(
        isinstance(data[k], list) and len(data[k]) == len(BASE[k]) for k in LIST_KEYS
    )


def translate_with_gemini(language):
    prompt = (
        f"Translate the values of this JSON into the language: {language}. "
        "Keep the keys exactly the same. Keep 'Shorts' and 'YouTube' as they are. "
        "Return only valid JSON.\n\n" + json.dumps(BASE, ensure_ascii=False)
    )
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    return json.loads(response.text)


def translate_with_google(language):
    from deep_translator import GoogleTranslator

    if "-" in language and len(language) <= 8:
        base = language.split("-")[0].lower()
        target = language if base == "zh" else base
    else:
        target = language.lower()

    keys = [k for k in BASE if k not in LIST_KEYS]
    texts = [BASE[k] for k in keys]
    for k in LIST_KEYS:
        texts += BASE[k]
    out = GoogleTranslator(source="en", target=target).translate_batch(texts)

    data = {k: out[i] for i, k in enumerate(keys)}
    pos = len(keys)
    for k in LIST_KEYS:
        data[k] = out[pos:pos + len(BASE[k])]
        pos += len(BASE[k])
    return data


def get_ui(language):
    """Returns (texts, translated_ok)."""
    if language.lower().startswith("en"):
        return BASE, True

    cache = ui_cache()
    if language in cache:
        return cache[language], True

    for method in (translate_with_gemini, translate_with_google):
        try:
            data = method(language)
            if is_valid(data):
                cache[language] = data
                return data, True
        except Exception:
            continue
    return BASE, False


def detect_browser_language():
    """Read the visitor's browser language, like 'pt-BR' or 'hi-IN'."""
    try:
        header = st.context.headers.get("Accept-Language", "")
        first = header.split(",")[0].split(";")[0].strip()
        if first:
            return first
    except Exception:
        pass
    return "hi-IN"  # fallback


browser_lang = detect_browser_language()
region = browser_lang.split("-")[1].upper() if "-" in browser_lang else ""

# Optional manual change (hidden by default)
with st.expander("🌐 Language"):
    manual = st.text_input("Type any language (example: Tamil, Français, 日本語)")

language = manual.strip() if manual.strip() else browser_lang
T, translated_ok = get_ui(language)

# ---------- Page ----------
st.title("🎬 " + T["title"])
st.write(T["intro"])
if region:
    st.caption(f"🌍 {region}")
if not translated_ok:
    st.info(
        f"Could not translate the page into '{language}', so it is shown in English. "
        "The results will still be written in your language if the AI knows it."
    )

topic = st.text_input(T["topic"], placeholder=T["placeholder"])
col1, col2 = st.columns(2)
with col1:
    type_label = st.selectbox(T["type"], T["types"])
with col2:
    tone_label = st.selectbox(T["tone"], T["tones"])
channel = st.text_input(T["channel"], placeholder=T["channel_ph"])

# Use the English words inside the AI prompt (works for any page language)
video_type = BASE["types"][T["types"].index(type_label)]
tone = BASE["tones"][T["tones"].index(tone_label)]

if st.button(T["button"]):
    if not topic.strip():
        st.warning(T["warn"])
    else:
        channel_line = (
            f'End the description with a short subscribe line for the channel "{channel.strip()}", '
            f'and make one of the hashtags the channel name.'
            if channel.strip()
            else ""
        )
        prompt = f"""You are a YouTube expert.
Video topic: {topic}
Video type: {video_type}
Tone: {tone}
Write everything in this language (language code or name): {language}.
Make the titles and tags fit what viewers in that language and region search for.
Match the tone in every section.

Give me these, with these exact headings (translate the headings too):
## Titles
5 catchy titles (under 60 characters)
## Thumbnail Text
5 short thumbnail texts (2 to 4 words each, big and bold, create curiosity)
## Hook Line
3 opening lines for the first 5 seconds of the video, so viewers don't scroll away
## Description
A good description (3-4 lines). {channel_line}
## Tags
15 tags, separated by commas
## Hashtags
8 hashtags"""

        with st.spinner(T["wait"]):
            try:
                result = ask_ai(prompt)
                st.markdown(result)
                st.code(result, language=None)
            except Exception as e:
                st.error(T["error"])
                st.caption(str(e))
