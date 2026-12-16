"""
memory_manager.py  —  Ella v0.2
JSON-file storage + hybrid memory decay with arousal weighting and deadline pinning.

How days work
    Day 1 = data["meta"]["start_date"].  Today = (date.today() - start_date).days + 1
    A memory's `created_day` / `last_accessed` / `pin_until_day` are day indices.

What each memory stores (required fields first)
    id, content, created_day,
    importance          (current, 0-10)   what is worth remembering, decays slowly by tier
    emotional_charge    (current, 0-1)    how strongly it is FELT right now, decays fast
    emotion_tag         free text, e.g. "sadness"
    last_accessed       day of creation or most recent recall; the decay timer starts here
    plus the bookkeeping the hybrid decay needs: valence, arousal, keywords,
    initial_importance, tier, importance_at_last_event, peak_charge,
    charge_at_last_event, stability_days, access_count, retention, status, pin_until_day
"""

import json
import math
import os
import re
import uuid
from datetime import date, timedelta

CONFIG = {
    # status thresholds
    "archive_importance": 2.0,       # below this Ella stops bringing it up by herself
    "archive_retention": 0.20,
    # Ebbinghaus stability at creation = base * emotion_multiplier(valence, arousal) * importance_factor
    "base_stability_days": 30.0,
    "emotion_factor": {"negative": 2.0, "positive": 1.5, "neutral": 0.75},
    "default_arousal": {"negative": 0.6, "positive": 0.5, "neutral": 0.2},
    "importance_factor": {"high": 3.0, "medium": 1.0, "low": 0.25},     # >7 / 4-7 / <4
    # importance lost per 15 days, by tier (initial importance >7 / 4-7 / <4)
    "tier_rate_per_15d": {"high": 0.1, "medium": 1.0, "low": 4.0},
    # what happens when the user brings a memory up (scaled by the gap since the last recall,
    # see access(): a recall after `full_boost_after_days` counts 100%, a next-day mention ~5%)
    "access_boost": 2.0,
    "full_boost_after_days": 20,
    "stability_growth": 1.8,         # each full recall makes the memory harder to forget
    "max_stability_days": 3650.0,
    "charge_bump_on_access": 0.3,
    "revive_floor": 2.5,             # an archived memory that is mentioned comes back at least here
    # how fast the sting fades (half-life in days)
    "charge_half_life_days": {"negative": 21, "positive": 35, "neutral": 14},
    "neutral_peak_charge": 0.2,
}

# The sample file is written so that its first launch lands on "Day 90" of the simulation.
SAMPLE_START_OFFSET_DAYS = 89


# --------------------------------------------------------------------------- storage

def load(path):
    """Read memories.json (or create an empty one) and make sure it has a start date."""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    data.setdefault("meta", {})
    data.setdefault("memories", [])
    if not data["meta"].get("start_date"):
        offset = SAMPLE_START_OFFSET_DAYS if data["memories"] else 0
        data["meta"]["start_date"] = (date.today() - timedelta(days=offset)).isoformat()
    for m in data["memories"]:
        _ensure_fields(m)
    return data


def save(data, path):
    """Atomic write: never leave a half-written file if the app is closed mid-save."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def today_day(data):
    start = date.fromisoformat(data["meta"]["start_date"])
    return (date.today() - start).days + 1


# --------------------------------------------------------------------------- create

def _tier(initial_importance):
    i0 = float(initial_importance)
    return "high" if i0 > 7 else ("medium" if i0 >= 4 else "low")


def _clamp_arousal(arousal, valence):
    if arousal is None:
        return CONFIG["default_arousal"].get(valence, 0.3)
    try:
        return round(max(0.0, min(1.0, float(arousal))), 3)
    except (TypeError, ValueError):
        return CONFIG["default_arousal"].get(valence, 0.3)


def _emotion_multiplier(valence, arousal):
    """Scale emotional stability protection by event arousal (0=calm preference, 1=acute event)."""
    base = CONFIG["emotion_factor"].get(valence, 0.75)
    if valence == "neutral":
        return base
    return round(1.0 + (base - 1.0) * arousal, 4)


def _peak_charge(i0, valence, arousal):
    if valence == "neutral":
        return CONFIG["neutral_peak_charge"]
    return round(max(0.15, (i0 / 10.0) * (0.35 + 0.65 * arousal)), 3)


def _ensure_fields(m):
    """Fill in bookkeeping fields a hand-written or v0.1 record may be missing."""
    i0 = float(m.setdefault("initial_importance", m.get("importance", 3)))
    m["tier"] = m.get("tier") or _tier(i0)
    charge = float(m.get("emotional_charge", 0.0))
    valence = m.get("valence") or _valence_from_tag(m.get("emotion_tag", ""))
    m["valence"] = valence
    if "arousal" not in m or m["arousal"] is None:
        inferred = charge if charge > 0 else CONFIG["default_arousal"].get(valence, 0.3)
        m["arousal"] = _clamp_arousal(inferred, valence)
    else:
        m["arousal"] = _clamp_arousal(m["arousal"], valence)
    m.setdefault("keywords", [])
    m.setdefault("importance_at_last_event", i0)
    m.setdefault("charge_at_last_event", charge)
    m.setdefault("peak_charge", max(charge, _peak_charge(i0, valence, m["arousal"])))
    m.setdefault("stability_days", CONFIG["base_stability_days"]
                 * _emotion_multiplier(valence, m["arousal"]) * CONFIG["importance_factor"][m["tier"]])
    m.setdefault("access_count", 0)
    m.setdefault("last_accessed", m.get("created_day", 1))
    m.setdefault("pin_until_day", None)
    m.setdefault("status", "active")
    m.setdefault("retention", 1.0)


def clean_keywords(keywords):
    """Drop empty / one-letter / stopword keywords ("user", "the") and near-duplicates.
    Matching ignores case, so "Maya" and "maya" count as the same keyword (first spelling kept)."""
    kept, seen = [], set()
    for k in (keywords or []):
        k = k.strip()
        if len(k) >= 2 and k.lower() not in _STOPWORDS and k.lower() not in seen:
            kept.append(k)
            seen.add(k.lower())
    return kept


def new_memory(content, importance, emotion_tag, valence, keywords, day,
               memory_id=None, arousal=None, pin_until_day=None):
    """Build one memory record."""
    i0 = max(1.0, min(10.0, float(importance)))
    valence = valence if valence in CONFIG["emotion_factor"] else "neutral"
    arousal_val = _clamp_arousal(arousal, valence)
    peak = _peak_charge(i0, valence, arousal_val)
    tier = _tier(i0)
    pin_day = int(pin_until_day) if pin_until_day is not None else None
    return {
        "id": memory_id or "M" + uuid.uuid4().hex[:8].upper(),
        "content": content,
        "created_day": day,
        "importance": i0,
        "emotional_charge": peak,
        "emotion_tag": emotion_tag,
        "last_accessed": day,
        "valence": valence,
        "arousal": arousal_val,
        "keywords": clean_keywords(keywords),
        "initial_importance": i0,
        "tier": tier,
        "importance_at_last_event": i0,
        "peak_charge": peak,
        "charge_at_last_event": peak,
        "stability_days": round(
            CONFIG["base_stability_days"]
            * _emotion_multiplier(valence, arousal_val)
            * CONFIG["importance_factor"][tier],
            4,
        ),
        "access_count": 0,
        "retention": 1.0,
        "status": "active",
        "pin_until_day": pin_day,
    }


# --------------------------------------------------------------------------- decay

def _refresh(m, today):
    """Recompute importance / retention / emotional_charge / status from the age.

    Idempotent: everything is derived from `age`, so calling it daily or once a month
    gives the same numbers.
    """
    c = CONFIG
    pinned = m.get("pin_until_day") is not None and today <= m["pin_until_day"]
    age = 0 if pinned else max(0, today - int(m["last_accessed"]))

    m["importance"] = round(max(0.0, m["importance_at_last_event"]
                                - c["tier_rate_per_15d"][m["tier"]] * age / 15), 3)
    m["retention"] = round(math.exp(-age / m["stability_days"]), 4)
    m["emotional_charge"] = round(m["charge_at_last_event"]
                                  * math.exp(-age / c["charge_half_life_days"][m["valence"]]), 3)

    if m["importance"] >= c["archive_importance"] and m["retention"] >= c["archive_retention"]:
        m["status"] = "active"        # Ella may bring it up by herself
    elif m["importance"] > 0 and m["retention"] > 0.02:
        m["status"] = "archived"      # only comes back if the user mentions it
    else:
        m["status"] = "forgotten"     # never retrieved; kept in the file for reference
    return m


def apply_decay(memories, today):
    """Run the hybrid decay on every memory (in place). Returns the memories it touched."""
    for m in memories:
        _ensure_fields(m)
        _refresh(m, today)
    return memories


def access(m, today, user_emotion="neutral"):
    """The user brought this memory up: reinforce it and wind its decay clock back.

    The spacing factor f = min(1, gap / full_boost_after_days) scales everything:
      f = 1   recall after 20+ days  -> +2.0 importance, timer fully reset (the simulation's rule)
      f ~ 0   mentioned again today  -> almost nothing, so daily chatter never inflates a memory
    A memory that had fallen below the active threshold is revived (to revive_floor * f).

    The sting only comes back when the user feels the same emotion while mentioning it
    (crying about the failed exam again); a casual mention adds a quarter of the bump.
    """
    c = CONFIG
    _refresh(m, today)   # decay up to today first, so the result does not depend on update frequency
    last = int(m["last_accessed"])
    gap = max(0, today - last)
    f = min(1.0, gap / c["full_boost_after_days"])

    boosted = m["importance"] + c["access_boost"] * f
    if m["importance"] < c["archive_importance"]:
        boosted = max(boosted, c["revive_floor"] * f)
    m["importance_at_last_event"] = round(min(10.0, boosted), 3)
    same_emotion = 1.0 if user_emotion == m["valence"] else 0.25
    m["charge_at_last_event"] = round(min(m["peak_charge"],
                                          m["emotional_charge"] + c["charge_bump_on_access"] * f * same_emotion), 3)
    m["stability_days"] = min(c["max_stability_days"], m["stability_days"] * (1 + (c["stability_growth"] - 1) * f))
    m["last_accessed"] = last + round(f * gap)
    m["access_count"] = int(m.get("access_count", 0)) + 1
    _refresh(m, today)
    return m


# --------------------------------------------------------------------------- retrieval

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "they", "their", "them", "user", "was", "were",
    "has", "have", "had", "you", "your", "but", "not", "again", "got", "get", "about", "after",
}
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_WORD = re.compile(r"[a-z0-9]{2,}")


def _tokens(text):
    """Lower-case ASCII words + Chinese character bigrams (no segmentation needed)."""
    text = text.lower()
    words = set(_ASCII_WORD.findall(text)) - _STOPWORDS
    for run in _CJK_RUN.findall(text):
        if len(run) == 1:
            words.add(run)
        words.update(run[i:i + 2] for i in range(len(run) - 1))
    return words


def find_duplicate(memories, new_mem):
    """Find an active or archived memory that is effectively the same as new_mem."""
    new_tokens = _tokens(new_mem.get("content", ""))
    new_keywords = {str(k).strip().lower() for k in new_mem.get("keywords", []) if str(k).strip()}
    for m in memories:
        if m.get("status") not in ("active", "archived"):
            continue
        old_tokens = _tokens(m.get("content", ""))
        union = new_tokens | old_tokens
        jaccard = len(new_tokens & old_tokens) / len(union) if union else 0.0
        old_keywords = {str(k).strip().lower() for k in m.get("keywords", []) if str(k).strip()}
        if jaccard >= 0.5 or len(new_keywords & old_keywords) >= 2:
            return m
    return None


def keywords_from_text(text):
    """Search keywords for a hand-written memory: English words + Chinese bigrams."""
    return clean_keywords([w for w in _ASCII_WORD.findall(text.lower()) if w not in _STOPWORDS]
                          + [run[i:i + 2] for run in _CJK_RUN.findall(text) for i in range(max(1, len(run) - 1))])


def retrieve(memories, user_text, today, top_k=3):
    """Top-k memories for the next reply.

    Every memory with a keyword hit or a shared word is ranked by (keyword hits, shared words,
    importance). Two strengths:
      cued=True   the user used one of the memory's own keywords -> "they brought it up",
                  the caller should reinforce it (see access())
      cued=False  only loose shared words -> used as context for the reply, never reinforced
    Archived and forgotten memories can still be matched (like a reminder jogging your memory);
    they only differ in what Ella surfaces on her own.
    The list is always padded up to k with the most salient ACTIVE memories (never reinforced),
    so Ella has some context even when only one memory matches.
    """
    text = user_text.lower()
    query = _tokens(user_text)
    found = []
    for m in memories:
        _refresh(m, today)
        kw_hits = {kw.lower() for kw in m.get("keywords", []) if len(kw.strip()) >= 2 and kw.lower() in text}
        shared = query & _tokens(m["content"])
        if kw_hits or shared:
            found.append((len(kw_hits), len(shared), m["importance"], m, sorted(kw_hits | shared), bool(kw_hits)))
    found.sort(key=lambda x: (-x[0], -x[1], -x[2]))
    results = [{"memory": m, "matched": h, "cued": strong} for _, _, _, m, h, strong in found[:top_k]]
    if len(results) < top_k:
        taken = {id(r["memory"]) for r in results}
        salient = sorted((m for m in memories if m["status"] == "active"),
                         key=lambda m: -(m["importance"] * m["retention"]))
        results += [{"memory": m, "matched": [], "cued": False} for m in salient if id(m) not in taken][:top_k - len(results)]
    return results


# --------------------------------------------------------------------------- emotion + prompt

_NEGATIVE = ["难过", "伤心", "累", "疲惫", "焦虑", "烦", "害怕", "担心", "孤独", "寂寞", "哭", "挂科", "失败",
             "崩溃", "压力", "抑郁", "没意思", "绝望", "后悔", "尴尬", "糟糕", "想死", "头疼", "睡不着",
             "sad", "tired", "exhausted", "anxious", "lonely", "cry", "cried", "failed", "depressed",
             "stressed", "awful", "miserable", "hopeless", "worthless", "upset", "angry"]
_POSITIVE = ["开心", "高兴", "爽", "棒", "太好了", "厉害", "搞定", "完成了", "通过了", "赢了", "舒服", "放松",
             "happy", "great", "awesome", "passed", "excited", "proud", "nice", "love", "yay"]


def detect_emotion(text):
    """Cheap keyword guess of the user's current emotion: negative / positive / neutral."""
    low = text.lower()
    words = re.findall(r"[a-z]+(?:'[a-z]+)*", low)
    word_set = set(words)
    english_negations = {"not", "no", "never", "don't", "doesn't", "didn't", "isn't", "wasn't", "aren't"}
    chinese_negations = ("不", "没", "没有", "别", "并非", "不算")

    def count(cues):
        # Chinese cues are matched as substrings, English cues only as whole words
        total = 0
        for cue in cues:
            if not cue.isascii():
                start = 0
                while True:
                    pos = low.find(cue, start)
                    if pos < 0:
                        break
                    prefix = low[max(0, pos - 4):pos]
                    if not any(prefix.endswith(neg) for neg in chinese_negations):
                        total += 1
                    start = pos + len(cue)
            elif cue in word_set:
                for i, word in enumerate(words):
                    if word == cue:
                        if not any(prev in english_negations for prev in words[max(0, i - 2):i]):
                            total += 1
        return total

    neg, pos = count(_NEGATIVE), count(_POSITIVE)
    if neg > pos:
        return "negative"
    if pos > neg:
        return "positive"
    return "neutral"


def _valence_from_tag(tag):
    low = str(tag).lower()
    if any(c in low for c in ("sad", "shame", "anger", "anx", "worr", "fear", "grief", "embarrass", "negative",
                              "难过", "伤心", "焦虑", "担心", "烦躁", "害怕", "羞", "尴尬", "悲")):
        return "negative"
    if any(c in low for c in ("joy", "happy", "pride", "hope", "warm", "love", "excit", "positive",
                              "开心", "高兴", "骄傲", "希望", "温暖", "喜")):
        return "positive"
    return "neutral"


def format_for_prompt(memories):
    """Memory notes for the prompt: importance (what it means) and sting (how it feels now)."""
    if not memories:
        return ["- (nothing relevant)"]
    return [
        "- [{id}] {content} | importance {imp:.1f}/10 | sting now {sting:.0f}% | {tag}".format(
            id=m["id"], content=m["content"], imp=m["importance"],
            sting=m["emotional_charge"] * 100, tag=m["emotion_tag"])
        for m in memories
    ]