"""
diary.py  —  Ella's end-of-day reflection & diary storage.

Summarizes recent conversation logs together with Ella's current JSON memory data
into short, first-person diary entries saved in diary.json.

Can be used by main.py (via the UI button or automatic end-of-day checks) or run
directly from the command line at the end of the day:
    python diary.py
"""

import json
import os
import uuid
from datetime import date, datetime

from openai import OpenAI

import memory_manager as mm

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MEMORIES_FILE = os.path.join(APP_DIR, "memories.json")
DEFAULT_DIARY_FILE = os.path.join(APP_DIR, "diary.json")
DEFAULT_CHAT_LOG_FILE = os.path.join(APP_DIR, "chat_logs.json")

DEFAULT_MODEL = "deepseek-chat"
DEFAULT_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
END_OF_DAY_HOUR = 22
MAX_CHAT_LOGS = 200
RECENT_LOGS_LIMIT = 24

DIARY_SYSTEM_PROMPT = """You are Ella (艾拉), writing a private, first-person diary entry at the end of the day about your friend (the user).

Voice & tone
- First-person ("I" / "我"), warm, a little lazy, candid, affectionate, never preachy or clinical.
- Write 3 to 6 natural sentences in plain prose (no bullet points, no headings, no numbered lists).
- Match the primary language of the recent chat logs (Chinese if they wrote in Chinese, English if they wrote in English). If there were no chats today, write in English.
- Never lecture, give unsolicited study plans, or use nagging phrases like "they should" or "they need to".

How to weave in memory data
- You receive RECENT CHAT LOGS and CURRENT MEMORIES (with importance, sting now, emotion tags, and flags like [new today] or [brought up today]).
- Let the memories shape your feelings naturally: high sting means you still feel soft or worried about it; low sting means it feels settled or like a gentle memory.
- NEVER copy raw memory IDs (like [M4]), percentages, or importance scores into the diary text."""


# --------------------------------------------------------------------------- atomic JSON storage

def _save_json(data, path):
    """Atomic write so diary.json / chat_logs.json are never left half-written."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_diary(path=DEFAULT_DIARY_FILE):
    """Load diary.json, or return an empty diary structure."""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("meta", {"version": "0.1"})
    data.setdefault("entries", [])
    return data


def save_diary(data, path=DEFAULT_DIARY_FILE):
    """Persist diary.json atomically."""
    _save_json(data, path)


def load_chat_logs(path=DEFAULT_CHAT_LOG_FILE):
    """Load persisted recent chat logs, or return an empty structure."""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("messages", [])
    return data


def save_chat_logs(data, path=DEFAULT_CHAT_LOG_FILE):
    """Persist chat_logs.json atomically, keeping a bounded recent history."""
    messages = data.get("messages", [])
    if len(messages) > MAX_CHAT_LOGS:
        data["messages"] = messages[-MAX_CHAT_LOGS:]
    _save_json(data, path)


def append_chat_turn(user_text, ella_text, day, path=DEFAULT_CHAT_LOG_FILE, today_date=None):
    """Record one user + Ella exchange for later end-of-day diary summarization."""
    logs = load_chat_logs(path)
    now_iso = datetime.now().isoformat(timespec="seconds")
    day_date = today_date or date.today().isoformat()
    logs["messages"].append({
        "id": uuid.uuid4().hex[:12],
        "role": "user",
        "content": user_text,
        "day": int(day),
        "date": day_date,
        "timestamp": now_iso,
        "summarized": False,
    })
    logs["messages"].append({
        "id": uuid.uuid4().hex[:12],
        "role": "assistant",
        "content": ella_text,
        "day": int(day),
        "date": day_date,
        "timestamp": now_iso,
        "summarized": False,
    })
    save_chat_logs(logs, path)
    return logs


def unsummarized_messages(chat_logs_data):
    """Return all logged messages that have not yet been summarized into a diary entry."""
    return [m for m in chat_logs_data.get("messages", []) if not m.get("summarized")]


def has_unsummarized_user_messages(chat_logs_data):
    """True when there is at least one real user message waiting to be summarized."""
    return any(m.get("role") == "user" and not m.get("summarized") for m in chat_logs_data.get("messages", []))


def _log_key(msg):
    if msg.get("id"):
        return ("id", msg["id"])
    return ("tuple", msg.get("timestamp"), msg.get("role"), msg.get("content"))


def mark_logs_summarized(chat_logs_data, target_messages):
    """Mark the given message dicts as summarized in place."""
    target_keys = {_log_key(m) for m in target_messages}
    for m in chat_logs_data.get("messages", []):
        if _log_key(m) in target_keys:
            m["summarized"] = True


# --------------------------------------------------------------------------- prompt building

def select_memories_for_diary(memory_data, target_day, limit=10):
    """Select active memories plus any memories created or recalled on target_day."""
    memories = memory_data.get("memories", [])
    touched_today = [
        m for m in memories
        if m.get("created_day") == target_day
        or (m.get("last_accessed") == target_day and m.get("access_count", 0) > 0)
    ]
    active = sorted(
        (m for m in memories if m.get("status") == "active"),
        key=lambda m: (-float(m.get("importance", 0)), -float(m.get("emotional_charge", 0))),
    )
    selected = []
    seen = set()
    for m in touched_today + active:
        if id(m) not in seen:
            selected.append(m)
            seen.add(id(m))
        if len(selected) >= limit:
            break
    return selected


def format_memories_for_diary(memory_data, target_day):
    """Format the current JSON memory data into readable diary context."""
    memories = memory_data.get("memories", [])
    active_count = sum(1 for m in memories if m.get("status") == "active")
    archived_count = sum(1 for m in memories if m.get("status") == "archived")
    forgotten_count = len(memories) - active_count - archived_count

    selected = select_memories_for_diary(memory_data, target_day)
    if not selected:
        return [f"(Memory summary: Day {target_day}, no stored memories yet)"], []

    lines = [f"(Memory summary: Day {target_day} | {active_count} active, {archived_count} archived, {forgotten_count} forgotten)"]
    used_ids = []
    for m in selected:
        used_ids.append(m.get("id", ""))
        flags = []
        if m.get("created_day") == target_day:
            flags.append("new today")
        elif m.get("last_accessed") == target_day and m.get("access_count", 0) > 0:
            flags.append("brought up today")
        pin_until = m.get("pin_until_day")
        if pin_until is not None and target_day <= pin_until:
            flags.append(f"pinned until day {pin_until}")
        if m.get("status") != "active":
            flags.append(m.get("status", "archived"))
        flag_str = f" | {', '.join(flags)}" if flags else ""
        lines.append(
            "- [{id}] {content} | importance {imp:.1f}/10 | sting now {sting:.0f}% | "
            "valence {val} | {tag} | recalled {cnt}x{flags}".format(
                id=m.get("id", "?"),
                content=m.get("content", ""),
                imp=float(m.get("importance", 0)),
                sting=float(m.get("emotional_charge", 0)) * 100,
                val=m.get("valence", "neutral"),
                tag=m.get("emotion_tag", "neutral"),
                cnt=int(m.get("access_count", 0)),
                flags=flag_str,
            )
        )
    return lines, [mid for mid in used_ids if mid]


def format_chat_logs_for_diary(chat_logs):
    """Format recent chat messages for the diary prompt."""
    if not chat_logs:
        return ["- (No conversations happened yet today — just a quiet day.)"]
    lines = []
    for msg in chat_logs[-RECENT_LOGS_LIMIT:]:
        speaker = "User" if msg.get("role") == "user" else "Ella"
        lines.append(f"- {speaker}: {msg.get('content', '').strip()}")
    return lines


def build_diary_prompt(chat_logs, memory_data, target_day, entry_date=None):
    """Build the user prompt sent to the LLM for Ella's diary summary."""
    day_date = entry_date or date.today().isoformat()
    memory_lines, used_ids = format_memories_for_diary(memory_data, target_day)
    chat_lines = format_chat_logs_for_diary(chat_logs)
    prompt = "\n".join([
        f"[DIARY DATE] Day {target_day} ({day_date})",
        "",
        "[RECENT CHAT LOGS]",
        *chat_lines,
        "",
        "[CURRENT MEMORIES]",
        *memory_lines,
        "",
        "Write Ella's short, first-person diary entry reflecting on today's conversations and what's on her mind.",
    ])
    return prompt, used_ids


# --------------------------------------------------------------------------- generation

def _has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def offline_diary_entry(chat_logs, memory_data, target_day):
    """Fallback diary entry when no API key is available (offline demo mode)."""
    user_msgs = [m.get("content", "").strip() for m in chat_logs if m.get("role") == "user" and m.get("content")]
    selected = select_memories_for_diary(memory_data, target_day, limit=3)
    top_mem = selected[0] if selected else None
    use_zh = any(_has_cjk(msg) for msg in user_msgs)

    if use_zh:
        if user_msgs:
            snippet = user_msgs[-1][:36]
            convo = f"今天聊了 {len(user_msgs)} 句，临走前还提到「{snippet}」。"
        else:
            convo = "今天挺安静的，没什么新对话，我也就窝着发了会儿呆。"
        if top_mem:
            mem_line = f"脑子里还惦记着：{top_mem['content']}。"
            if float(top_mem.get("emotional_charge", 0)) >= 0.4:
                feeling = "情绪好像还贴得挺近的，希望今晚能睡个好觉。"
            else:
                feeling = "那件事现在听起来平静多了，慢慢来就好。"
        else:
            mem_line = ""
            feeling = "明天再接着慢慢聊吧。"
        return f"{convo}{mem_line}{feeling}（离线演示模式：未配置 DeepSeek API key）"

    if user_msgs:
        snippet = user_msgs[-1][:60]
        unit = "message" if len(user_msgs) == 1 else "messages"
        convo = f'We talked a bit today ({len(user_msgs)} {unit}), ending around "{snippet}".'
    else:
        convo = "Quiet day today—we didn't really talk, so I just curled up and rested."
    if top_mem:
        fact = top_mem["content"][0].lower() + top_mem["content"][1:] if top_mem.get("content") else ""
        if float(top_mem.get("emotional_charge", 0)) >= 0.4:
            mem_line = f" I keep thinking about how {fact}; it still feels pretty raw."
        else:
            mem_line = f" I still remember {fact}, though it feels calmer now."
    else:
        mem_line = ""
    return f"{convo}{mem_line} Tomorrow is another day. (offline demo mode: no DeepSeek key)"


def generate_diary_text(client, chat_logs, memory_data, target_day, entry_date=None, model=DEFAULT_MODEL):
    """Ask the LLM to summarize recent chat logs and memories into Ella's diary entry."""
    prompt, used_ids = build_diary_prompt(chat_logs, memory_data, target_day, entry_date=entry_date)
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": DIARY_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.8,
        max_tokens=320,
    )
    text = (resp.choices[0].message.content or "").strip()
    return text, used_ids


def _resolve_logs_for_manual_entry(logs_data, session_messages, target_day):
    """Pick unsummarized logs first, then today's logs, then active session user turns."""
    pending = unsummarized_messages(logs_data)
    if any(m.get("role") == "user" for m in pending):
        return pending, True

    today_logs = [m for m in logs_data.get("messages", []) if m.get("day") == target_day]
    if any(m.get("role") == "user" for m in today_logs):
        return today_logs, False

    if session_messages:
        real_turns = [
            m for m in session_messages
            if m.get("role") == "user" or (
                m.get("role") == "assistant" and not m.get("content", "").startswith("Oh hey, you're here.")
            )
        ]
        if any(m.get("role") == "user" for m in real_turns):
            return real_turns, False
    return [], False


def write_diary_entry(
    diary_path=DEFAULT_DIARY_FILE,
    chat_log_path=DEFAULT_CHAT_LOG_FILE,
    memory_data=None,
    memories_path=DEFAULT_MEMORIES_FILE,
    client=None,
    mood="",
    session_messages=None,
    chat_logs_override=None,
    target_day=None,
    entry_date=None,
    model=DEFAULT_MODEL,
):
    """Generate and save a diary entry to diary.json. Returns the created entry dict."""
    if memory_data is None:
        memory_data = mm.load(memories_path)
        day_now = mm.today_day(memory_data)
        mm.apply_decay(memory_data["memories"], day_now)
    else:
        day_now = mm.today_day(memory_data)

    day_idx = int(target_day if target_day is not None else day_now)
    day_date = entry_date or date.today().isoformat()

    logs_data = load_chat_logs(chat_log_path)
    mark_pending = False
    if chat_logs_override is not None:
        logs_to_summarize = list(chat_logs_override)
    else:
        logs_to_summarize, mark_pending = _resolve_logs_for_manual_entry(logs_data, session_messages, day_idx)

    if client is not None:
        entry_text, used_ids = generate_diary_text(
            client, logs_to_summarize, memory_data, day_idx, entry_date=day_date, model=model
        )
        source = "llm"
    else:
        _, used_ids = build_diary_prompt(logs_to_summarize, memory_data, day_idx, entry_date=day_date)
        entry_text = offline_diary_entry(logs_to_summarize, memory_data, day_idx)
        source = "offline"

    if not entry_text:
        raise ValueError("LLM returned an empty diary entry.")

    entry = {
        "id": "D" + uuid.uuid4().hex[:8].upper(),
        "date": day_date,
        "day": day_idx,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "mood": mood or "quiet",
        "entry": entry_text,
        "memory_ids": used_ids,
        "message_count": len(logs_to_summarize),
        "source": source,
    }

    diary_data = load_diary(diary_path)
    diary_data["entries"].append(entry)
    save_diary(diary_data, diary_path)

    if chat_logs_override is not None:
        mark_logs_summarized(logs_data, chat_logs_override)
        save_chat_logs(logs_data, chat_log_path)
    elif mark_pending:
        mark_logs_summarized(logs_data, logs_to_summarize)
        save_chat_logs(logs_data, chat_log_path)

    return entry


def maybe_write_end_of_day_diary(
    client,
    memory_data,
    today,
    diary_path=DEFAULT_DIARY_FILE,
    chat_log_path=DEFAULT_CHAT_LOG_FILE,
    mood="",
    idle_gap=None,
    now=None,
    model=DEFAULT_MODEL,
):
    """Automatically summarize unsummarized logs when a day ends (day rollover or long absence).

    - Day rollover: unsummarized user messages exist from an earlier day (< today).
    - End-of-day idle: user has been away > idle threshold (idle_gap is set) and there are
      unsummarized user messages from today (when late evening or after a long pause).
    Returns a list of newly written diary entries (empty when nothing needed summarizing).
    """
    if client is None:
        return []

    logs_data = load_chat_logs(chat_log_path)
    pending = unsummarized_messages(logs_data)
    if not any(m.get("role") == "user" for m in pending):
        return []

    current_dt = now or datetime.now()
    today_iso = current_dt.date().isoformat()
    created = []

    # 1) Summarize any completed earlier days first, grouped by day
    earlier = [m for m in pending if m.get("day", today) < today or m.get("date", today_iso) < today_iso]
    if earlier:
        groups = {}
        for m in earlier:
            key = (int(m.get("day", today - 1)), m.get("date", today_iso))
            groups.setdefault(key, []).append(m)
        for (log_day, log_date), batch in sorted(groups.items()):
            if not any(m.get("role") == "user" for m in batch):
                continue
            entry = write_diary_entry(
                diary_path=diary_path,
                chat_log_path=chat_log_path,
                memory_data=memory_data,
                client=client,
                mood=mood,
                chat_logs_override=batch,
                target_day=log_day,
                entry_date=log_date,
                model=model,
            )
            created.append(entry)

    # 2) If the user went away past the inactivity threshold (sleepy end-of-day note), wrap up today
    logs_data = load_chat_logs(chat_log_path)
    today_pending = [m for m in unsummarized_messages(logs_data) if m.get("day", today) == today]
    if idle_gap and any(m.get("role") == "user" for m in today_pending):
        entry = write_diary_entry(
            diary_path=diary_path,
            chat_log_path=chat_log_path,
            memory_data=memory_data,
            client=client,
            mood=mood,
            chat_logs_override=today_pending,
            target_day=today,
            entry_date=today_iso,
            model=model,
        )
        created.append(entry)

    return created


# --------------------------------------------------------------------------- CLI entrypoint

def _load_cli_api_key():
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    secrets_path = os.path.join(APP_DIR, ".streamlit", "secrets.toml")
    if os.path.exists(secrets_path):
        try:
            import tomllib
            with open(secrets_path, "rb") as f:
                return str(tomllib.load(f).get("DEEPSEEK_API_KEY", "")).strip() or None
        except Exception:
            pass
    return None


if __name__ == "__main__":
    api_key = _load_cli_api_key()
    llm_client = OpenAI(api_key=api_key, base_url=DEFAULT_BASE_URL) if api_key else None
    mem_data = mm.load(DEFAULT_MEMORIES_FILE)
    current_day = mm.today_day(mem_data)
    mm.apply_decay(mem_data["memories"], current_day)
    saved = write_diary_entry(
        diary_path=DEFAULT_DIARY_FILE,
        chat_log_path=DEFAULT_CHAT_LOG_FILE,
        memory_data=mem_data,
        client=llm_client,
        mood="reflective 🌙",
        target_day=current_day,
    )
    print(f"Saved diary entry {saved['id']} (Day {saved['day']}, {saved['date']}, source={saved['source']}):")
    print(saved["entry"])
