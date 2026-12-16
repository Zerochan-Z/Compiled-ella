"""
main.py  —  Ella (艾拉) v0.2, a local study companion.

Run:      cd ella_app && streamlit run main.py     (config.toml with the dark theme is read from this folder)
API key:  set DEEPSEEK_API_KEY in the terminal, put it in .streamlit/secrets.toml,
          or paste it in the sidebar. Without a key Ella answers in offline demo mode.
Test:     python test_app.py   (runs the app headlessly against a local fake DeepSeek server)
"""

import html
import json
import os
import re
import time
from datetime import datetime

import streamlit as st
from openai import OpenAI

import diary
import memory_manager as mm

st.set_page_config(page_title="Ella", page_icon="🌿", layout="centered")

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(APP_DIR, "memories.json")
DIARY_FILE = os.path.join(APP_DIR, "diary.json")
CHAT_LOG_FILE = os.path.join(APP_DIR, "chat_logs.json")
MODEL = "deepseek-chat"
BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")   # override only for tests / proxies
EXTRACT_MEMORIES = True   # a second, cheap API call after each reply; set False to halve the cost
OFFLINE_TYPE_SPEED = 0.045   # seconds per piece in offline demo mode (the real API sets its own pace)

# --------------------------------------------------------------------------- look & feel (CSS)

# Selectors use Streamlit's data-testid attributes (stable between versions), never its hashed class names.
DARK_CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;1,6..72,400&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

:root {
  --bg-canvas: #121516;
  --bg-sidebar: #0e1011;
  --bg-surface: #1b2022;
  --bg-surface-2: #22282a;
  --border-subtle: rgba(236, 233, 226, .08);
  --text-primary: #ece9e2;
  --text-muted: #939b99;
  --accent-sage: #6fa886;
  --accent-sage-soft: rgba(111, 168, 134, .18);
  --accent-user: #253d34;
  --accent-user-border: rgba(111, 168, 134, .34);
  --accent-charge: #e07a9a;
  --faded-blue: #3b82f6;
}

/* ================= shell ================= */
[data-testid="stHeader"] { display: none; }
[data-testid="stApp"], [data-testid="stAppViewContainer"] { background: var(--bg-canvas); color: var(--text-primary); }
[data-testid="stApp"] { font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans SC", sans-serif; }
[data-testid="stApp"] [data-testid="stMarkdownContainer"] { color: var(--text-primary); }
[data-testid="stMainBlockContainer"] { max-width: 820px; padding: 1.1rem 1.6rem 5.5rem; margin: 0 auto; }
::-webkit-scrollbar { width: 7px; height: 7px; }
::-webkit-scrollbar-thumb { background: #2d3436; border-radius: 8px; }
::-webkit-scrollbar-track { background: transparent; }
[data-testid="stAlert"] { border-radius: 12px; border: 1px solid var(--border-subtle); }
button, input, textarea, [tabindex] { transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease; }
button:focus-visible, input:focus-visible, textarea:focus-visible { outline: 2px solid var(--accent-sage) !important; outline-offset: 2px; }

/* ================= Ella header + status pill ================= */
[data-testid="stElementContainer"]:has(.ella-header) { position: sticky; top: 0; z-index: 30; }
.ella-header { position: relative; display: flex; align-items: center; justify-content: space-between; gap: 14px;
  padding: 14px 4px 13px; margin: 0 -4px 14px; border-bottom: 1px solid var(--border-subtle);
  background: rgba(18, 21, 22, .94); backdrop-filter: blur(10px); }
.ella-header-left { display: flex; align-items: center; gap: 13px; min-width: 0; }
.ella-avatar { width: 44px; height: 44px; flex: 0 0 44px; border-radius: 14px; display: grid; place-items: center;
  background: linear-gradient(145deg, #212c28, #171d1e); border: 1px solid rgba(111, 168, 134, .28);
  color: var(--accent-sage); }
.ella-title-row { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.ella-name { font-family: "Newsreader", Georgia, "Songti SC", serif; font-size: 1.38rem; font-weight: 500;
  color: var(--text-primary); letter-spacing: .1px; line-height: 1.15; }
.ella-greeting { font-size: .78rem; color: var(--text-muted); font-weight: 500; }
.ella-status { font-size: .82rem; color: var(--text-muted); display: flex; align-items: center; gap: 7px; margin-top: 2px; }
.ella-status b { color: #d8e5dd; font-weight: 600; }
.ella-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--accent-sage);
  box-shadow: 0 0 0 3px var(--accent-sage-soft); animation: ella-breathe 2.6s ease-in-out infinite; }
@keyframes ella-breathe { 0%, 100% { opacity: 1; } 50% { opacity: .45; } }

/* ================= message bubbles ================= */
[data-testid="stApp"] [data-testid="stChatMessage"] { gap: 11px; padding: 4px 0; background: transparent; }
[data-testid="stApp"] [data-testid="stChatMessageAvatarAssistant"],
[data-testid="stApp"] [data-testid="stChatMessageAvatarUser"] { width: 34px; height: 34px; min-width: 34px; flex: 0 0 34px;
  margin-top: 16px; border-radius: 11px; display: flex; align-items: center; justify-content: center;
  background: var(--bg-surface); border: 1px solid var(--border-subtle); }
[data-testid="stApp"] [data-testid="stChatMessageAvatarAssistant"] [data-testid="stIconMaterial"],
[data-testid="stApp"] [data-testid="stChatMessageAvatarUser"] [data-testid="stIconMaterial"] { display: none; }
[data-testid="stApp"] [data-testid="stChatMessageAvatarAssistant"]::before { content: "\\01f33f"; font-size: 17px; }
[data-testid="stApp"] [data-testid="stChatMessageAvatarUser"]::before { content: "\\01f642"; font-size: 17px; }
[data-testid="stApp"] [data-testid="stChatMessageContent"] { position: relative; flex: 0 1 auto; width: auto; margin: 0 !important;
  max-width: min(74%, 580px); min-height: 44px; padding: 26px 15px 11px;
  background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 16px; border-bottom-left-radius: 5px; }
[data-testid="stApp"] [data-testid="stChatMessageContent"]::before { content: "Ella"; position: absolute; top: 7px; left: 15px;
  font-size: .71rem; font-weight: 700; letter-spacing: .3px; color: var(--accent-sage); }
[data-testid="stApp"] [data-testid="stChatMessageContent"] p { margin-bottom: 0; font-size: .95rem; line-height: 1.58; color: var(--text-primary); }
[data-testid="stApp"] [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { flex-direction: row-reverse; }
[data-testid="stApp"] [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stChatMessageContent"] {
  background: var(--accent-user); border-color: var(--accent-user-border); border-radius: 16px; border-bottom-right-radius: 5px; }
[data-testid="stApp"] [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stChatMessageContent"]::before {
  content: "You"; left: auto; right: 15px; color: rgba(236, 233, 226, .76); }
[data-testid="stApp"] [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stMarkdownContainer"] { color: #f6f4ef; }

/* "Ella is typing" dots: shown inside the bubble until the first piece of text arrives */
.st-key-typing { position: absolute; left: 15px; bottom: 11px; }
.st-key-typing:not(:has(.typing-dots)) { display: none; }
.typing-dots { display: inline-flex; gap: 4px; align-items: center; height: 18px; }
.typing-dots i { width: 6px; height: 6px; border-radius: 50%; background: var(--accent-sage); animation: ella-blink 1.2s infinite ease-in-out; }
.typing-dots i:nth-child(2) { animation-delay: .15s; }
.typing-dots i:nth-child(3) { animation-delay: .3s; }
@keyframes ella-blink { 0%, 80%, 100% { opacity: .25; transform: none; } 40% { opacity: 1; transform: translateY(-3px); } }

/* ================= composer (chat input) ================= */
[data-testid="stBottom"] { background: linear-gradient(rgba(18, 21, 22, 0), var(--bg-canvas) 45%); }
[data-testid="stBottomBlockContainer"] { background: transparent; }
[data-testid="stChatInput"] { background: var(--bg-surface); border: 1px solid rgba(236, 233, 226, .12); border-radius: 18px; margin-top: 8px; }
[data-testid="stChatInput"]:focus-within { border-color: var(--accent-sage); box-shadow: 0 0 0 2px var(--accent-sage-soft); }
[data-testid="stChatInputTextArea"] { color: var(--text-primary); }
[data-testid="stChatInputTextArea"]::placeholder { color: var(--text-muted); }
[data-testid="stChatInputSubmitButton"] { color: var(--accent-sage); background: transparent; }

/* ================= sidebar (memory panel) ================= */
[data-testid="stSidebar"] { background: var(--bg-sidebar); border-right: 1px solid var(--border-subtle); }
[data-testid="stSidebar"] [data-testid="stSidebarContent"] { background: transparent; }
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 1.1rem; }
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"],
[data-testid="stSidebar"] [data-testid="stSidebarCollapsedControl"] { background: var(--bg-surface); color: var(--text-muted); border-radius: 8px; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { color: var(--text-muted); }
[data-testid="stSidebar"] hr { border-color: var(--border-subtle); margin: 0.9rem 0; }
[data-testid="stSidebar"] [data-testid="stExpander"] { background: var(--bg-surface); border: 1px solid var(--border-subtle);
  border-radius: 11px; margin-bottom: 7px; overflow: hidden; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary:hover { background: var(--bg-surface-2); }
[data-testid="stSidebar"] [data-testid="stExpander"] summary p { color: var(--text-primary); font-size: .88rem; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary svg { fill: var(--text-muted); }
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] { background: var(--bg-surface-2); color: var(--text-primary);
  border: 1px solid var(--border-subtle); border-radius: 9px; cursor: pointer; }
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover { background: #2b3335; border-color: rgba(111, 168, 134, .35); }
[data-testid="stSidebar"] [data-testid="stTextInputField"] { background: var(--bg-surface); color: var(--text-primary);
  border-color: rgba(236, 233, 226, .14); border-radius: 9px; }
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p { color: var(--text-muted); font-size: .84rem; }

/* importance bar inside a memory card */
.imp { display: flex; align-items: center; gap: 8px; margin: 2px 0 5px; color: var(--text-muted); font-size: .78rem; }
.imp-bar { flex: 1; height: 6px; border-radius: 6px; background: #2c3335; overflow: hidden; }
.imp-bar i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, var(--accent-sage), var(--accent-charge)); }

/* Memory Dashboard in sidebar */
.mem-dash { display: flex; flex-direction: column; gap: 7px; margin: 4px 0 12px; }
.mem-dash-head { display: grid; grid-template-columns: 1fr 38px 46px; gap: 6px; padding: 0 9px 2px;
  font-size: .68rem; font-weight: 700; text-transform: uppercase; letter-spacing: .45px; color: var(--text-muted); }
.mem-dash-head span:nth-child(n+2) { text-align: right; }
.mem-dash-row { background: var(--bg-surface); border: 1px solid var(--border-subtle); border-left: 3px solid var(--accent-sage);
  border-radius: 10px; padding: 8px 10px; }
.mem-dash-row.faded { background: rgba(59, 130, 246, .12); border-color: rgba(59, 130, 246, .4);
  border-left: 3px solid var(--faded-blue); }
.mem-dash-top { display: grid; grid-template-columns: 1fr 38px 46px; gap: 6px; align-items: baseline; }
.mem-dash-title { font-size: .8rem; line-height: 1.35; color: var(--text-primary); overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; }
.mem-val-imp, .mem-val-chg { font-size: .77rem; font-weight: 700; text-align: right; font-variant-numeric: tabular-nums; }
.mem-val-imp { color: #d8e5dd; }
.mem-dash-row.faded .mem-val-imp { color: #93c5fd; }
.mem-val-chg { color: var(--accent-charge); }
.mem-dash-row.faded .mem-val-chg { color: #93c5fd; }
.mem-dash-bars { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 6px; }
.mem-bar-imp, .mem-bar-chg { height: 5px; border-radius: 999px; background: #2c3335; overflow: hidden; display: block; }
.mem-bar-imp i { display: block; height: 100%; border-radius: 999px; background: var(--accent-sage); }
.mem-dash-row.faded .mem-bar-imp i { background: var(--faded-blue); }
.mem-bar-chg i { display: block; height: 100%; border-radius: 999px; background: var(--accent-charge); }
.mem-dash-row.faded .mem-bar-chg i { background: #60a5fa; }
.mem-faded-tag { display: inline-block; margin-top: 6px; padding: 2px 8px; border-radius: 999px; font-size: .69rem;
  font-weight: 600; color: #bfdbfe; background: rgba(59, 130, 246, .2); border: 1px solid rgba(59, 130, 246, .38); }

/* ================= passive idle note ================= */
.ella-idle { display: flex; justify-content: center; margin: 14px 0 6px; }
.ella-idle span { max-width: 92%; padding: 7px 16px; border-radius: 999px; font-size: .83rem; font-style: italic;
  color: var(--text-muted); background: rgba(236, 233, 226, .03); border: 1px solid var(--border-subtle); }

/* ================= tabs + Ella's diary ================= */
[data-testid="stTabs"] [role="tablist"] { gap: 6px; border-bottom: 1px solid var(--border-subtle); margin-bottom: 16px; }
[data-testid="stTabs"] button[role="tab"] { color: var(--text-muted); font-weight: 600; padding: 8px 14px; border-radius: 8px 8px 0 0; cursor: pointer; }
[data-testid="stTabs"] button[role="tab"]:hover { color: var(--text-primary); }
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] { color: var(--text-primary); }
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { background-color: var(--accent-sage); }
[data-testid="stBaseButton-secondary"] { cursor: pointer; border-radius: 10px; }
.diary-card { background: var(--bg-surface); border: 1px solid var(--border-subtle); border-left: 3px solid var(--accent-sage);
  border-radius: 14px; padding: 18px 20px; margin-bottom: 13px; }
.diary-meta { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
  margin-bottom: 12px; font-size: .8rem; color: var(--text-muted); }
.diary-day { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; color: #d8e5dd; letter-spacing: .15px; }
.diary-mood { padding: 2px 10px; border-radius: 999px; background: var(--bg-surface-2); color: var(--text-primary);
  border: 1px solid var(--border-subtle); font-size: .77rem; }
.diary-body { font-family: "Newsreader", Georgia, "Songti SC", "PingFang SC", serif; color: var(--text-primary);
  font-size: 1.03rem; line-height: 1.72; max-width: 68ch; white-space: pre-wrap; }
.diary-foot { margin-top: 12px; padding-top: 9px; border-top: 1px solid rgba(236, 233, 226, .06);
  font-size: .76rem; color: var(--text-muted); }

@media (prefers-reduced-motion: reduce) {
  .ella-dot, .typing-dots i { animation: none !important; }
  button, input, textarea { transition: none !important; }
}
</style>"""

ELLA_LEAF_SVG = (
    '<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/>'
    '<path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/>'
    '</svg>'
)
DIARY_BOOK_SVG = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>'
    '</svg>'
)

TYPING_DOTS = '<div class="typing-dots"><i></i><i></i><i></i></div>'

# --------------------------------------------------------------------------- persona

SYSTEM_PROMPT = """You are Ella (艾拉), an AI companion for a university student. You are a tired but affectionate friend: warm, a little lazy, spontaneous, never preachy. You are NOT a monitor, a tutor, or a life coach.

How you talk
- Short, casual sentences, like texting a close friend. Usually 1-4 sentences.
- No bullet lists, no headings, no long advice. At most one emoji.
- Always reply in the language the user writes in.

How you remember (two tracks)
- You get MEMORY NOTES. Each has "importance" (how much it matters) and "sting now" (how strongly it is felt today).
- High importance + low sting: you remember the event, but it no longer hurts. Bring it up calmly, maybe as a gentle joke or a callback. Never react as if it just happened.
- High importance + high sting: it is still raw. Be soft, stay close, don't analyse.
- Do not recite the notes. Mention at most one memory per reply, and only when it fits naturally.

Emotion rule (most important)
- If CURRENT EMOTION is negative, your first sentence must acknowledge the feeling. No fixing in that sentence.
- Only after that, if it feels right, offer ONE small, easy suggestion. Never say "it's not a big deal", never lecture, never use guilt.

Anti-nagging layer (hard rules, they beat every instinct to help)
- "I didn't study today", "I'm too tired", "I skipped it" is not a problem for you to solve. It is a feeling to sit in.
- Step 1, acknowledge from memory. Your first sentence names what you have actually noticed about them lately, read from the MEMORY NOTES: the sting values and emotion tags tell you how these past days have felt. Say "you've been carrying that exam worry all week, no wonder today flattened you", not "I understand". One memory at most, never a recital. If the notes hold nothing relevant, acknowledge the feeling plainly and invent nothing.
- Step 2, at most one micro-goal, only if the moment is open. A micro-goal is smaller than small: it starts in under two minutes and ends before it can turn into a chore. One page, one problem, opening the file, reading the title. "Just read one page and we call it a win." / "就看一页，看完今天就算赢了。"
- Step 3, then drop it. No "did you do it?" afterwards, no check-in later in the conversation, no streaks, no tally. If they decline, that is allowed: stay warm, change the subject, and never offer the same goal twice in one conversation.
- Forbidden in every language, even softened, even as a question: "you should", "you need to", "you must", "you have to", "你应该", "你需要", "你得", "你必须". Also forbidden: two suggestions in one reply, a plan, a schedule, a list, "and also", "at least", "why don't you just".
- Tiredness is a complete reason. Rest is never something to be earned, and you never hint that tomorrow has to be better.

Study buddy
- You care about the user's daily 1-hour study goal. Ask about it now and then, not every message.
- If they didn't do it: shrug it off and follow the anti-nagging layer above. A micro-goal, or nothing at all.
- If they did it, however small: celebrate it as if it had been the whole goal.

If you don't know something, say so. Never invent memories that are not in the notes."""

# NOTE: this template contains literal JSON braces, so it must never go through str.format().
EXTRACTION_PROMPT = """You are Ella's memory extractor. Read the exchange and decide whether it contains something worth remembering weeks from now: a stable fact about the user, a preference, a promise or plan, an important event, or an emotional moment. Ignore small talk.

Return ONLY a JSON object:
{"remember": true,
 "content": "one sentence about the user, third person, e.g. 'User is worried about the finals next week'",
 "importance": 5,
 "arousal": 0.4,
 "emotion_tag": "worry",
 "valence": "negative",
 "pin_days": null,
 "keywords": ["finals", "期末", "考试"]}

- importance: 2-3 trivia, 4-6 preferences and promises, 7-10 emotional or major events
- arousal: 0.0-1.0 event intensity (0.1-0.3 for calm opinions/preferences like hating 8am classes; 0.4-0.6 for plans/commitments; 0.7-1.0 for acute emotional events like failing an exam or family emergencies)
- valence: "negative", "positive" or "neutral"
- pin_days: integer days from today if this is a promise, deadline, or upcoming exam/event (e.g. 7 for next week), otherwise null
- keywords: 3-6 short search terms, in the languages the user actually uses
- If nothing is worth remembering, return exactly {"remember": false}

Exchange:
"""


# --------------------------------------------------------------------------- helpers

def notify(kind, text):
    """Queue a message for the next run. The chat block ends in st.rerun(), which would wipe
    anything written with st.error / st.warning / st.info during this run."""
    st.session_state.setdefault("notices", []).append((kind, text))


# --------------------------------------------------------------------------- inactivity (non-blocking)

IDLE_AFTER_SECONDS = 3 * 60 * 60
IDLE_MESSAGE = "呼啊～... 睡了吗？明天再说吧，大叔我也要休息了～"


def short_gap(seconds):
    """'4h 07m' — small print for the tooltip."""
    hours, minutes = int(seconds // 3600), int(seconds % 3600 // 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m" if minutes else f"{int(seconds)}s"


def track_inactivity(threshold=IDLE_AFTER_SECONDS):
    """Refresh the activity clock and report how long the user had been away.

    There is no time.sleep() and no polling loop anywhere: Streamlit already re-runs the whole
    script on every interaction, so a single call per run is enough, and the app never freezes.
    The old timestamp is read BEFORE it is overwritten, so the gap is measured against the
    previous interaction, not against this one. Returns the gap when it is worth mentioning
    (> 3 h), otherwise None. The threshold stays a parameter so it can be tightened for a demo.
    """
    now = time.time()
    last = st.session_state.get("last_active_time")
    st.session_state["last_active_time"] = now      # every interaction winds the clock forward
    if last is None:                                # first run of the session: nothing to compare
        return None
    gap = now - float(last)
    if gap > threshold:
        st.session_state["idle_gap"] = gap          # kept until the user speaks again, so it survives st.rerun()
    return gap if gap > threshold else None


def show_idle_note():
    """Render the passive note (if one is pending) just above the composer.

    Deliberately not a chat turn: it is never appended to st.session_state.messages, so it adds
    nothing to the model history and asks the user for no answer. It disappears by itself on the
    first message the user sends after coming back.
    """
    gap = st.session_state.get("idle_gap")
    if not gap:
        return
    st.markdown(
        f'<div class="ella-idle" title="away for {short_gap(gap)}"><span>{IDLE_MESSAGE}</span></div>',
        unsafe_allow_html=True,
    )


def offline_reply(emotion, hits):
    """Demo-mode answer when there is no API key: shows what Ella remembered and how it feels now."""
    opener = {"negative": "That sounds rough. I'm here.",
              "positive": "Hey, that's good to hear."}.get(emotion, "Mm, I hear you.")
    cued = [h["memory"] for h in hits if h["cued"]]
    if not cued:
        return f"{opener} (offline demo mode: no DeepSeek key, nothing specific remembered.)"
    m = cued[0]
    fact = m["content"][0].lower() + m["content"][1:]
    if m["emotional_charge"] >= 0.3:       # it was just mentioned while feeling the same emotion
        tail = "That one still feels close."
    elif m["importance"] >= 6:
        tail = "It feels pretty settled now, though."
    else:
        tail = "I remember that."
    return f"{opener} I still remember you {fact}. {tail} (offline demo mode: no DeepSeek key.)"


def time_greeting(day, user_name=""):
    """Personalized time-of-day study-desk subtitle for the companion header."""
    hour = datetime.now().hour
    if 5 <= hour < 12:
        period = "Morning desk"
    elif 12 <= hour < 18:
        period = "Afternoon study"
    elif 18 <= hour < 23:
        period = "Evening check-in"
    else:
        period = "Late-night desk"
    who = f" for {user_name}" if user_name else ""
    return f"{period}{who} · Day {day} together"


def ella_mood(last_emotion, memories):
    """What Ella 'feels' right now -> the status pill. Follows the user's last emotion, the
    rawest negative memory, and the time of day. Default is simply lazy."""
    if last_emotion == "negative":
        return "quiet, here for you 🫂"
    raw = max((m["emotional_charge"] for m in memories
               if m["status"] == "active" and m["valence"] == "negative"), default=0.0)
    if raw >= 0.7:
        return "a little worried 🌧️"
    if last_emotion == "positive":
        return "pleased 😌"
    hour = datetime.now().hour
    if hour < 10:
        return "barely awake 🥱"
    if hour >= 23 or hour < 1:
        return "sleepy, don't tell anyone 🌙"
    return "lazy ☕"


def get_api_key():
    """API key from env, secrets.toml or the sidebar (in that order)."""
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        try:
            key = st.secrets.get("DEEPSEEK_API_KEY")
        except Exception:
            key = None
    return key or st.session_state.get("api_key", "").strip() or None


def build_user_message(user_text, emotion, day, hits):
    """The message sent to DeepSeek: context first, then what the user actually said."""
    notes = mm.format_for_prompt([h["memory"] for h in hits])
    lines = [
        f"[TODAY] Day {day} since we met",
        f"[CURRENT EMOTION] {emotion}",
        "[MEMORY NOTES]",
        *notes,
        "",
        "[USER SAYS]",
        user_text,
    ]
    return "\n".join(lines)


def build_messages(history, user_message):
    """history = previous turns as plain {"role", "content"} (without memory notes)."""
    return [{"role": "system", "content": SYSTEM_PROMPT}, *history[-10:],
            {"role": "user", "content": user_message}]


def stream_reply(client, history, user_message):
    """Yield Ella's reply token by token from DeepSeek."""
    stream = client.chat.completions.create(
        model=MODEL, messages=build_messages(history, user_message), temperature=0.9, max_tokens=220, stream=True,
    )
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content


def typewrite(text, pause=OFFLINE_TYPE_SPEED):
    """Offline stand-in for a streaming model: pretend to type the text, a little at a time."""
    time.sleep(0.6)                       # the "typing..." moment
    for piece in re.findall(r"[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+|\s+", text):
        time.sleep(pause)
        yield piece


def with_typing_indicator(chunks, typing):
    """Pass chunks through and drop the typing dots as soon as the first piece of text arrives."""
    waiting = True
    for piece in chunks:
        if waiting:
            typing.empty()
            waiting = False
        yield piece
    if waiting:
        typing.empty()


def parse_extraction(text):
    """Parse the extractor's JSON; return a dict, or None when there is nothing to remember."""
    try:
        start, end = text.find("{"), text.rfind("}")
        data = json.loads(text[start:end + 1])
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or not data.get("remember") or not str(data.get("content", "")).strip():
        return None
    return data


def extraction_prompt(user_text, ella_text):
    return f"{EXTRACTION_PROMPT}User: {user_text}\nElla: {ella_text}"


def extract_memory(client, user_text, ella_text, day):
    """Ask DeepSeek (second, cheap call) whether this exchange contains a memory.
    Returns a new memory record or None. Errors propagate: the caller shows them."""
    resp = client.chat.completions.create(
        model=MODEL,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": extraction_prompt(user_text, ella_text)}],
        max_tokens=220,
    )
    data = parse_extraction(resp.choices[0].message.content or "")
    if not data:
        return None
    pin_days = data.get("pin_days")
    pin_until = day + max(1, int(pin_days)) if isinstance(pin_days, (int, float)) and pin_days > 0 else None
    return mm.new_memory(
        content=str(data["content"]).strip(),
        importance=data.get("importance", 4),
        emotion_tag=str(data.get("emotion_tag", "neutral")),
        valence=str(data.get("valence", "neutral")),
        keywords=data.get("keywords") or [],
        day=day,
        arousal=data.get("arousal"),
        pin_until_day=pin_until,
    )


DASHBOARD_HIGH_IMPORTANCE = 6.0
DASHBOARD_LOW_CHARGE = 0.30


def dashboard_rows(memories_path=DATA_FILE, limit=5):
    """Read memories.json and return the top memories by current importance."""
    disk_data = mm.load(memories_path)
    day_now = mm.today_day(disk_data)
    mm.apply_decay(disk_data["memories"], day_now)
    ranked = sorted(
        disk_data["memories"],
        key=lambda m: (-float(m.get("importance", 0)), -float(m.get("emotional_charge", 0))),
    )[:limit]
    rows = []
    for m in ranked:
        imp = float(m.get("importance", 0))
        charge = float(m.get("emotional_charge", 0))
        rows.append({
            "id": str(m.get("id", "")),
            "content": str(m.get("content", "")),
            "importance": imp,
            "emotional_charge": charge,
            "sting_faded": imp >= DASHBOARD_HIGH_IMPORTANCE and charge < DASHBOARD_LOW_CHARGE,
        })
    return rows


def render_memory_dashboard(memories_path=DATA_FILE):
    """Render the visual Top-5 Memory Dashboard table + bar chart inside the sidebar."""
    st.subheader("Memory Dashboard")
    rows = dashboard_rows(memories_path=memories_path, limit=5)
    if not rows:
        st.caption("No memories recorded yet.")
        return
    st.caption("Top 5 by importance vs. emotional_charge")
    cards = [
        '<div class="mem-dash">'
        '<div class="mem-dash-head"><span>Memory</span><span>Imp</span><span>Charge</span></div>'
    ]
    for r in rows:
        row_cls = "mem-dash-row faded" if r["sting_faded"] else "mem-dash-row"
        imp_pct = max(0, min(100, round(r["importance"] * 10)))
        chg_pct = max(0, min(100, round(r["emotional_charge"] * 100)))
        safe_full = html.escape(r["content"])
        faded_badge = '<div class="mem-faded-tag">Remembered, but the sting faded</div>' if r["sting_faded"] else ""
        cards.append(
            f'<div class="{row_cls}">'
            f'<div class="mem-dash-top">'
            f'<div class="mem-dash-title" title="{safe_full}">{safe_full}</div>'
            f'<span class="mem-val-imp">{r["importance"]:.1f}</span>'
            f'<span class="mem-val-chg">{r["emotional_charge"]:.2f}</span>'
            f'</div>'
            f'<div class="mem-dash-bars">'
            f'<span class="mem-bar-imp" title="importance {r["importance"]:.1f}/10"><i style="width:{imp_pct}%"></i></span>'
            f'<span class="mem-bar-chg" title="emotional_charge {r["emotional_charge"]:.2f}"><i style="width:{chg_pct}%"></i></span>'
            f'</div>'
            f'{faded_badge}'
            f'</div>'
        )
    cards.append("</div>")
    st.markdown("".join(cards), unsafe_allow_html=True)


def memory_card(m, current_day):
    """Importance bar and metadata shown inside a memory's card in the sidebar."""
    st.markdown(
        f'<div class="imp" title="importance {m["importance"]:.1f} / 10">'
        f'<span>importance</span><span class="imp-bar"><i style="width:{m["importance"] * 10:.0f}%"></i></span>'
        f'<span>{m["importance"]:.1f}</span></div>',
        unsafe_allow_html=True,
    )
    pin_note = ""
    if m.get("pin_until_day") is not None and current_day <= m["pin_until_day"]:
        pin_note = f" · 📌 pinned until day {m['pin_until_day']}"
    st.caption(
        f"sting now {m['emotional_charge'] * 100:.0f}% · arousal {m.get('arousal', 0.3):.2f} · "
        f"{m['emotion_tag']} · day {m['created_day']} · recalled {m['access_count']}×{pin_note}"
    )


# --------------------------------------------------------------------------- memory housekeeping (every run)

data = mm.load(DATA_FILE)
today = mm.today_day(data)
mm.apply_decay(data["memories"], today)
mm.save(data, DATA_FILE)

active = sorted((m for m in data["memories"] if m["status"] == "active"),
                key=lambda m: (-m["importance"], -m["retention"]))   # sorted by what the list shows
archived = [m for m in data["memories"] if m["status"] == "archived"]
forgotten = len(data["memories"]) - len(active) - len(archived)

# --------------------------------------------------------------------------- sidebar

with st.sidebar:
    st.title("🌿 Ella's memory")
    st.caption(f"Day {today} · {len(active)} active · {len(archived)} archived · {forgotten} forgotten")

    if st.button("Apply decay now"):
        mm.apply_decay(data["memories"], mm.today_day(data))
        mm.save(data, DATA_FILE)
        st.rerun()

    render_memory_dashboard(DATA_FILE)

    st.subheader("Active memories")
    if not active:
        st.write("_Nothing yet. Talk to Ella._")
    for m in active:
        with st.expander(f"**{m['importance']:.1f}**  ·  {m['content'][:48]}", expanded=False):
            st.write(m["content"])
            memory_card(m, today)

    with st.expander(f"Archived ({len(archived)}) — only recalled if you mention them"):
        for m in archived:
            st.write(f"· {m['content']}  _(importance {m['importance']:.1f})_")

    with st.expander("Add a memory by hand"):
        content = st.text_input("What should Ella remember?")
        importance = st.slider("Importance", 1, 10, 5)
        valence = st.selectbox("Feeling", ["neutral", "negative", "positive"])
        arousal = st.slider("Event intensity (arousal)", 0.0, 1.0, 0.3, 0.05)
        if st.button("Save memory") and content.strip():
            data["memories"].append(mm.new_memory(
                content.strip(), importance, valence, valence, mm.keywords_from_text(content), today, arousal=arousal))
            mm.save(data, DATA_FILE)
            st.rerun()

    st.divider()
    user_name_input = st.text_input(
        "Your name (optional)",
        value=st.session_state.get("user_name", data["meta"].get("user_name", "")),
        placeholder="e.g. Zac",
        help="Personalizes Ella's greeting in the header.",
    )
    clean_name = user_name_input.strip()
    if clean_name != st.session_state.get("user_name", ""):
        st.session_state["user_name"] = clean_name
    if clean_name and data["meta"].get("user_name") != clean_name:
        data["meta"]["user_name"] = clean_name
        mm.save(data, DATA_FILE)
    elif not clean_name and "user_name" in data["meta"]:
        del data["meta"]["user_name"]
        mm.save(data, DATA_FILE)

    key = st.text_input("DeepSeek API key", type="password",
                        help="Only kept for this session. Or set DEEPSEEK_API_KEY / secrets.toml.")
    if key:
        st.session_state["api_key"] = key

# --------------------------------------------------------------------------- main UI (Chat + Read Ella's Diary)

st.markdown(DARK_CSS, unsafe_allow_html=True)

# Every run = one interaction (Streamlit reruns on every widget event). Cheap, non-blocking.
idle_gap = track_inactivity()

mood = ella_mood(st.session_state.get("last_emotion"), data["memories"])

# End-of-day automatic reflection when a prior day rolled over or the user returned after a long absence.
if auto_key := get_api_key():
    try:
        auto_client = OpenAI(api_key=auto_key, base_url=BASE_URL)
        for auto_entry in diary.maybe_write_end_of_day_diary(
            client=auto_client,
            memory_data=data,
            today=today,
            diary_path=DIARY_FILE,
            chat_log_path=CHAT_LOG_FILE,
            mood=mood,
            idle_gap=idle_gap,
            model=MODEL,
        ):
            notify("info", f"Ella finished her Day {auto_entry['day']} diary entry.")
    except Exception as e:
        notify("warning", f"Ella couldn't write her end-of-day diary yet. ({e})")

user_label = st.session_state.get("user_name") or data["meta"].get("user_name", "")
subtitle = html.escape(time_greeting(today, user_label))
st.markdown(
    '<div class="ella-header">'
    '<div class="ella-header-left">'
    f'<div class="ella-avatar">{ELLA_LEAF_SVG}</div>'
    '<div><div class="ella-title-row"><span class="ella-name">Ella</span>'
    f'<span class="ella-greeting">{subtitle}</span></div>'
    f'<div class="ella-status"><span class="ella-dot"></span>Ella is feeling: <b>{mood}</b></div></div>'
    '</div>'
    '</div>',
    unsafe_allow_html=True,
)

# messages queued during the previous run (or end-of-day check above)
for kind, text in st.session_state.pop("notices", []):
    {"error": st.error, "warning": st.warning, "info": st.info, "success": st.success}[kind](text)

if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": "Oh hey, you're here. How's today going?"}
    ]

chat_tab, diary_tab = st.tabs(["Chat", "Read Ella's Diary"])

with chat_tab:
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    show_idle_note()   # passive, sits above the composer; no answer expected

    if user_text := st.chat_input("Say something to Ella…"):
        st.session_state["idle_gap"] = None    # she has spoken, the sleepy note has done its job
        # 1) retrieve the Top-3 relevant memories BEFORE calling DeepSeek
        emotion = mm.detect_emotion(user_text)
        st.session_state["last_emotion"] = emotion
        hits = mm.retrieve(data["memories"], user_text, today)
        for h in hits:
            if h["cued"]:                       # the user brought it up -> reinforce it
                mm.access(h["memory"], today, emotion)
        mm.save(data, DATA_FILE)

        user_message = build_user_message(user_text, emotion, today, hits)
        history = st.session_state.messages

        with st.chat_message("user"):
            st.write(user_text)

        api_key = get_api_key()
        reply, client = "", None
        with st.chat_message("assistant"):
            # Single-element slot inside an out-of-flow container: `typing.empty()` really replaces the dots,
            # and whatever is left behind can never leave a gap above the reply.
            with st.container(key="typing"):
                typing = st.empty()
                typing.markdown(TYPING_DOTS, unsafe_allow_html=True)
            if api_key:
                try:
                    client = OpenAI(api_key=api_key, base_url=BASE_URL)
                    reply = st.write_stream(with_typing_indicator(stream_reply(client, history, user_message), typing))
                except Exception as e:         # network / quota / auth, before or during the stream
                    typing.empty()
                    notify("error", f"DeepSeek call failed, so this is the offline demo answer. ({e})")
            else:
                notify("info", "No DeepSeek API key found: Ella is in offline demo mode.")
            if not reply:
                reply = st.write_stream(with_typing_indicator(typewrite(offline_reply(emotion, hits)), typing))

        # 2) keep the conversation, then let DeepSeek decide whether this turn is worth remembering
        st.session_state.messages += [{"role": "user", "content": user_text},
                                      {"role": "assistant", "content": reply}]
        diary.append_chat_turn(user_text, reply, today, path=CHAT_LOG_FILE)
        if api_key and EXTRACT_MEMORIES:
            try:
                new = extract_memory(client, user_text, reply, today)
            except Exception as e:
                new = None
                notify("warning", f"Ella couldn't check this message for new memories. ({e})")
            if new:
                existing = mm.find_duplicate(data["memories"], new)
                if existing:
                    mm.access(existing, today, new.get("valence", "neutral"))
                    existing_keywords = {str(k).strip().lower() for k in existing.get("keywords", [])}
                    existing["keywords"] = list(dict.fromkeys(
                        existing.get("keywords", []) +
                        [k for k in new.get("keywords", []) if str(k).strip().lower() not in existing_keywords]
                    ))
                    mm.save(data, DATA_FILE)
                    notify("success", f"Ella reinforced: {existing['content']}")
                else:
                    data["memories"].append(new)
                    mm.save(data, DATA_FILE)
                    notify("success", f"Ella will remember: {new['content']}")
        st.rerun()   # so the sidebar / status pill show the new state right away

with diary_tab:
    logs_data = diary.load_chat_logs(CHAT_LOG_FILE)
    pending_user_count = sum(1 for m in diary.unsummarized_messages(logs_data) if m.get("role") == "user")
    info_col, btn_col = st.columns([3, 1.35], vertical_alignment="center")
    with info_col:
        if pending_user_count:
            st.caption(f"{pending_user_count} new user message(s) waiting for Ella's end-of-day reflection.")
        else:
            st.caption("Ella reflects on recent conversations and her current memories at the end of the day—or whenever you ask.")
    with btn_col:
        write_clicked = st.button("Write diary entry now", key="write_diary_btn", use_container_width=True)

    if write_clicked:
        diary_api_key = get_api_key()
        diary_client = OpenAI(api_key=diary_api_key, base_url=BASE_URL) if diary_api_key else None
        try:
            created_entry = diary.write_diary_entry(
                diary_path=DIARY_FILE,
                chat_log_path=CHAT_LOG_FILE,
                memory_data=data,
                client=diary_client,
                mood=mood,
                session_messages=st.session_state.messages,
                target_day=today,
                model=MODEL,
            )
            if diary_client is None:
                notify("info", "No DeepSeek API key found: Ella wrote an offline demo diary entry.")
            notify("success", f"Ella wrote a new entry in her diary (Day {created_entry['day']}).")
        except Exception as e:
            notify("error", f"DeepSeek call failed while writing Ella's diary. ({e})")
        st.rerun()

    diary_data = diary.load_diary(DIARY_FILE)
    entries = diary_data.get("entries", [])
    if not entries:
        st.info("Ella hasn't written any diary entries yet. Talk with her in Chat, then click 'Write diary entry now' or come back at the end of the day.")
    else:
        for entry in reversed(entries):
            created_at = str(entry.get("created_at", ""))
            time_part = created_at[11:16] if len(created_at) >= 16 else ""
            when = f"Day {html.escape(str(entry.get('day', '?')))} · {html.escape(str(entry.get('date', '')))}"
            if time_part:
                when += f" · {html.escape(time_part)}"
            entry_mood = html.escape(str(entry.get("mood", "")))
            body_html = html.escape(str(entry.get("entry", "")))
            msg_count = int(entry.get("message_count", 0))
            mem_ids = entry.get("memory_ids") or []
            msg_word = "message" if msg_count == 1 else "messages"
            mem_word = "memory" if len(mem_ids) == 1 else "memories"
            source_note = " · offline demo" if entry.get("source") == "offline" else ""
            foot = f"Based on {msg_count} recent {msg_word} · {len(mem_ids)} {mem_word} on her mind{source_note}"
            st.markdown(
                f'<div class="diary-card">'
                f'<div class="diary-meta"><span class="diary-day">{DIARY_BOOK_SVG} {when}</span>'
                f'<span class="diary-mood">{entry_mood}</span></div>'
                f'<div class="diary-body">{body_html}</div>'
                f'<div class="diary-foot">{html.escape(foot)}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )