"""AI song generator: English or Hindi, male or female voice, 2:30 or 3:00."""
import json
import os
import tempfile
import time

import gradio as gr
import requests
from dotenv import load_dotenv

load_dotenv()

GROQ_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
ACE_URL = os.getenv("ACE_URL", "http://127.0.0.1:8001")  # ACE-Step on this Mac

LANGUAGES = {"English": "en", "Hindi": "hi"}
LENGTHS = {"2:30": 150, "3:00": 180}
STYLES = ["Pop", "Bollywood", "Romantic ballad", "Folk", "Rap", "Devotional", "Kids"]


def check(response):
    if not response.ok:
        raise gr.Error(f"Service error {response.status_code}: {response.text[:300]}")
    return response.json()


def write_lyrics(description, language, style, length):
    if not description.strip():
        raise gr.Error("Please describe the song first.")
    if len(description.split()) > 100:
        raise gr.Error("Please keep the description to 100 words or fewer.")
    if not GROQ_KEY:
        raise gr.Error("GROQ_API_KEY is missing from the .env file.")

    script = "Devanagari script" if language == "Hindi" else "English"
    system = (
        f"You are a songwriter. Write original {language} lyrics in {script} "
        f"for a {style} song lasting {length} minutes. Use these section tags in "
        "English: [Verse], [Chorus], [Bridge], [Outro]. Write two verses, a "
        "repeated chorus and a bridge, about 200 to 280 words. Do not copy "
        "existing songs or imitate real artists. Refuse abusive or hateful "
        "requests. Return only the lyrics."
    )
    data = check(requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        json={
            "model": GROQ_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": description},
            ],
        },
        timeout=90,
    ))
    return data["choices"][0]["message"]["content"].strip()


def make_song(lyrics, language, voice, style, length):
    if not lyrics.strip():
        raise gr.Error("Write or paste the lyrics first.")
    try:
        task = check(requests.post(f"{ACE_URL}/release_task", json={
            "prompt": f"{style} song, {voice.lower()} vocals, clear singing",
            "lyrics": lyrics,
            "vocal_language": LANGUAGES[language],
            "audio_duration": LENGTHS[length],
            "audio_format": "mp3",
            "batch_size": 1,
            "thinking": False,
        }, timeout=600))["data"]["task_id"]
    except requests.ConnectionError:
        raise gr.Error("Start the ACE-Step server first (see the steps).")

    for _ in range(720):  # wait up to about an hour
        time.sleep(5)
        item = check(requests.post(
            f"{ACE_URL}/query_result",
            json={"task_id_list": [task]},
            timeout=600,
        ))["data"][0]
        if item["status"] == 2:
            raise gr.Error("Song generation failed. Check the server Terminal.")
        if item["status"] == 1:
            break
    else:
        raise gr.Error("The song took too long.")

    path = json.loads(item["result"])[0]["file"]
    audio = requests.get(f"{ACE_URL}{path}", timeout=120)
    audio.raise_for_status()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
        f.write(audio.content)
        return f.name


with gr.Blocks(title="Song Maker") as demo:
    gr.Markdown(
        "# Song Maker\nDescribe your song, check the lyrics, then create it. "
        "Your text is sent to outside AI services, so leave out private details."
    )
    description = gr.Textbox(label="What is the song about? (up to 100 words)", lines=3)
    with gr.Row():
        language = gr.Radio(list(LANGUAGES), value="English", label="Language")
        voice = gr.Radio(["Female", "Male"], value="Female", label="Voice")
        length = gr.Radio(list(LENGTHS), value="2:30", label="Length")
    style = gr.Dropdown(STYLES, value="Pop", label="Style")
    lyrics_button = gr.Button("1. Write lyrics")
    lyrics = gr.Textbox(label="Lyrics (you can edit them)", lines=14)
    song_button = gr.Button("2. Create song", variant="primary")
    song = gr.Audio(label="Your song", type="filepath")

    lyrics_button.click(write_lyrics, [description, language, style, length], lyrics)
    song_button.click(make_song, [lyrics, language, voice, style, length], song)

if __name__ == "__main__":
    demo.queue().launch()
