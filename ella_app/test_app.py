"""
test_app.py  —  headless end-to-end test for Ella v0.2.

Runs main.py through Streamlit's AppTest against a local stand-in for the DeepSeek API,
so the whole path (retrieval -> prompt -> OpenAI SDK over HTTP -> reply -> memory extraction)
is exercised without a real API key. A temporary copy of memories.json is used; the real
file in this folder is never touched.

Run:  .venv/Scripts/python test_app.py
"""

import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from streamlit.testing.v1 import AppTest

import diary
import memory_manager as mm

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"\n        [{detail}]" if detail and not cond else ""))


# --------------------------------------------------------------------------- fake DeepSeek

class FakeDeepSeek(BaseHTTPRequestHandler):
    mode = "ok"            # "ok" | "error" | "extract"
    requests = []

    def log_message(self, *args):          # keep the test output quiet
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeDeepSeek.requests.append(body)
        if FakeDeepSeek.mode == "error":
            raw, ctype = b'{"error":{"message":"fake server is down"}}', "application/json"
            self.send_response(500)
        else:
            last = body["messages"][-1]["content"]
            if "memory extractor" in last:
                if FakeDeepSeek.mode == "extract" and "数据库" in last:
                    content = json.dumps({"remember": True, "content": "User has a databases exam next Friday",
                                          "importance": 7, "arousal": 0.8, "emotion_tag": "worry",
                                          "valence": "negative", "pin_days": 10,
                                          "keywords": ["databases", "数据库", "exam"]}, ensure_ascii=False)
                else:
                    content = '{"remember": false}'
            elif "[DIARY DATE]" in last:
                mems_seen = re.findall(r"^- \[([^\]]+)\]", last, flags=re.M)
                chats_seen = [l for l in last.split("[RECENT CHAT LOGS]", 1)[1].split("[CURRENT MEMORIES]", 1)[0].splitlines() if l.startswith("- ")]
                date_line = last.splitlines()[0]
                content = f"Dear diary ({date_line}): I talked with my friend ({len(chats_seen)} lines) and kept {', '.join(mems_seen[:3])} in mind."
            else:
                notes = re.findall(r"^- \[([^\]]+)\]", last, flags=re.M)
                emotion = re.search(r"\[CURRENT EMOTION\] (\w+)", last).group(1)
                said = last.split("[USER SAYS]", 1)[1].strip()
                content = f"[fake] notes={','.join(notes)} emotion={emotion} said={said}"
            if body.get("stream"):          # chat replies are streamed as server-sent events
                pieces = [content[i:i + 6] for i in range(0, len(content), 6)] or [""]
                events = [{"id": "chatcmpl-fake", "object": "chat.completion.chunk", "created": 0,
                           "model": body["model"],
                           "choices": [{"index": 0, "delta": {"content": p}, "finish_reason": None}]}
                          for p in pieces]
                events[-1]["choices"][0]["finish_reason"] = "stop"
                raw = ("".join(f"data: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events)
                       + "data: [DONE]\n\n").encode("utf-8")
                ctype = "text/event-stream"
            else:
                raw = json.dumps({"id": "chatcmpl-fake", "object": "chat.completion", "created": 0,
                                  "model": body["model"],
                                  "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                                               "finish_reason": "stop"}],
                                  "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}},
                                 ensure_ascii=False).encode("utf-8")
                ctype = "application/json"
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


server = HTTPServer(("127.0.0.1", 0), FakeDeepSeek)
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["DEEPSEEK_BASE_URL"] = f"http://127.0.0.1:{server.server_port}/v1"


# --------------------------------------------------------------------------- helpers

def start(with_key=True, mode="ok"):
    """Fresh app in a temp folder with a copy of the real files."""
    FakeDeepSeek.mode, FakeDeepSeek.requests = mode, []
    os.environ["DEEPSEEK_API_KEY"] = "sk-test" if with_key else ""
    tmp = tempfile.mkdtemp(prefix="ella_test_")
    for name in ("main.py", "memory_manager.py", "diary.py", "memories.json"):
        shutil.copy(os.path.join(HERE, name), tmp)
    if tmp not in sys.path:
        sys.path.insert(0, tmp)
    at = AppTest.from_file(os.path.join(tmp, "main.py"), default_timeout=120)
    at.run()
    return at, tmp


def mems(tmp):
    with open(os.path.join(tmp, "memories.json"), encoding="utf-8") as f:
        return {m["id"]: m for m in json.load(f)["memories"]}


def say(at, message):
    at.chat_input[0].set_value(message).run()
    return at


def text(msg):
    """Text of a chat message (AppTest keeps it in child markdown elements; role is `.name`)."""
    return "\n".join(m.value for m in msg.markdown)


def expander(at, fragment):
    found = [e for e in at.sidebar.expander if fragment in e.label]
    return found[0] if found else None


def recalled_times(exp):
    caps = " ".join(c.value for c in exp.caption)
    found = re.search(r"recalled (\d+)×", caps)
    return int(found.group(1)) if found else None


def widget(at, kind, label):
    """Sidebar widget looked up by its label (AppTest selectors take a key, not a predicate)."""
    found = [w for w in getattr(at.sidebar, kind) if w.label == label]
    return found[0] if found else None


def chat_requests():
    return [
        r for r in FakeDeepSeek.requests
        if "memory extractor" not in r["messages"][-1]["content"]
        and "[DIARY DATE]" not in r["messages"][-1]["content"]
    ]


def extraction_requests():
    return [r for r in FakeDeepSeek.requests if "memory extractor" in r["messages"][-1]["content"]]


def diary_requests():
    return [r for r in FakeDeepSeek.requests if "[DIARY DATE]" in r["messages"][-1]["content"]]


def note(sent, memory_id):
    """The MEMORY NOTES line for one memory, as sent to DeepSeek."""
    line = [l for l in sent.split("\n") if l.startswith(f"- [{memory_id}]")]
    return line[0] if line else ""


def counts(tmp):
    return {k: (v["access_count"], v["importance_at_last_event"]) for k, v in mems(tmp).items()}


def mood(at):
    """Text of Ella's status pill, e.g. 'lazy ☕' (the <style> block also mentions the class name, so match the text)."""
    for md in at.markdown:
        found = re.search(r"Ella is feeling: <b>(.*?)</b>", md.value)
        if found:
            return found.group(1)
    return None


DEFAULT_MOODS = {"lazy ☕", "barely awake 🥱", "sleepy, don't tell anyone 🌙"}   # depends on the time of day


# --------------------------------------------------------------------------- 0. arousal & pinning unit checks

pref_neg = mm.new_memory("User dislikes rain", 5, "irritation", "negative", ["rain"], 1, arousal=0.2)
event_neg = mm.new_memory("User got into a bike accident", 5, "fear", "negative", ["bike"], 1, arousal=0.95)
mm.apply_decay([pref_neg, event_neg], 31)
check("arousal: mild negative preference decays faster than high-arousal negative event",
      pref_neg["stability_days"] < event_neg["stability_days"] and pref_neg["retention"] < event_neg["retention"],
      (pref_neg["stability_days"], event_neg["stability_days"], pref_neg["retention"], event_neg["retention"]))


# --------------------------------------------------------------------------- 1. normal run with a key

at, tmp = start(with_key=True, mode="extract")
check("startup: no exception", not at.exception, str(at.exception))
caps = [c.value for c in at.sidebar.caption]
check("startup: sidebar caption shows Day 90 and the memory counts",
      any("Day 90" in c and "5 active" in c and "1 archived" in c and "4 forgotten" in c for c in caps), caps)
labels = [e.label for e in at.sidebar.expander]
check("startup: 5 active memories listed + Archived (1) + manual add",
      len(labels) == 7 and any("Archived (1)" in l for l in labels), labels)
shown = [re.match(r"\*\*([\d.]+)\*\*", l).group(1) for l in labels[:5]]
check("startup: active memories are listed by importance", shown == ["8.8", "8.5", "7.7", "6.0", "2.6"], labels)
check("startup: greeting message shown",
      len(at.chat_message) == 1 and text(at.chat_message[0]).startswith("Oh hey") and at.chat_message[0].name == "assistant")
with open(os.path.join(tmp, "memories.json"), encoding="utf-8") as f:
    check("startup: start_date written on first launch", bool(json.load(f)["meta"]["start_date"]))
    startup_mems = mems(tmp)
    check("startup: pinned M7 stays frozen on Day 90",
          startup_mems["M7"]["pin_until_day"] == 150
          and startup_mems["M7"]["importance"] == 6.0
          and startup_mems["M7"]["retention"] == 1.0,
          startup_mems["M7"])
check("look: dark messaging theme CSS is injected",
      any("<style>" in md.value and 'data-testid="stChatMessage"' in md.value and ".typing-dots" in md.value
          for md in at.markdown))
check("look: status pill shows 'Ella is feeling: …' with a default mood", mood(at) in DEFAULT_MOODS, mood(at))

say(at, "最近好累，一想到线性代数挂科就想哭")
check("chat 1: no exception", not at.exception, str(at.exception))
check("chat 1: user + assistant messages rendered",
      len(at.chat_message) == 3 and at.chat_message[1].name == "user" and at.chat_message[2].name == "assistant"
      and text(at.chat_message[1]) == "最近好累，一想到线性代数挂科就想哭", [(m.name, text(m)) for m in at.chat_message])
req = chat_requests()[-1]
check("chat 1: the reply is requested as a token stream", req.get("stream") is True)
check("chat 1: system prompt is the first message", req["messages"][0]["role"] == "system" and "Ella" in req["messages"][0]["content"])
sys_prompt = req["messages"][0]["content"]
check("chat 1: the anti-nagging layer is actually sent to the model",
      "Anti-nagging layer" in sys_prompt and "micro-goal" in sys_prompt
      and "we call it a win" in sys_prompt and "你应该" in sys_prompt and "you should" in sys_prompt,
      sys_prompt[:120])
check("chat 1: nagging is forbidden for tiredness/not-studying, and no plan is allowed",
      "too tired" in sys_prompt and "two suggestions in one reply" in sys_prompt
      and "no check-in later" in sys_prompt, sys_prompt[-200:])
sent = req["messages"][-1]["content"]
check("chat 1: negative emotion detected and the user's words are in the prompt",
      "[CURRENT EMOTION] negative" in sent and sent.rstrip().endswith("最近好累，一想到线性代数挂科就想哭"), sent)
check("chat 1: exactly Top-3 notes, the cued memory first, padded with the most salient ones"
      " (the pinned promise outranks the older exam result)",
      sent.count("\n- [") == 3 and "[M4]" in sent.split("\n")[3] and "[M10]" in sent.split("\n")[4] and "[M7]" in sent.split("\n")[5], sent)
check("chat 1: dual-track notes carry importance AND sting (crying about it again -> sting back up)",
      "importance 10.0/10" in note(sent, "M4") and "sting now 32%" in note(sent, "M4"), note(sent, "M4"))
check("chat 1: a padded memory keeps its faded sting", "sting now 20%" in note(sent, "M10"), note(sent, "M10"))
reply = text(at.chat_message[2])
check("chat 1: streamed reply reassembled exactly from the SSE pieces",
      reply == "[fake] notes=M4,M10,M7 emotion=negative said=最近好累，一想到线性代数挂科就想哭", reply)
check("look: after an upset message the pill reads 'quiet, here for you'", mood(at) == "quiet, here for you 🫂", mood(at))
check("look: typing dots are gone once the reply is in",
      not any("typing-dots" in md.value for cm in at.chat_message for md in cm.markdown))
m = mems(tmp)
check("chat 1: M4 reinforced in memories.json", m["M4"]["access_count"] == 1 and m["M4"]["last_accessed"] == 90
      and m["M4"]["importance_at_last_event"] == 10.0 and m["M4"]["emotional_charge"] > 0.3, m["M4"])
e4 = expander(at, "Linear Algebra")
check("chat 1: sidebar shows the reinforced memory first, with 'recalled 1×' and importance 10.0",
      e4 is not None and at.sidebar.expander[0] is e4 and e4.label.startswith("**10.0**") and recalled_times(e4) == 1,
      e4.label if e4 else "expander not found")
check("chat 1: padded memories are NOT reinforced", m["M10"]["access_count"] == 0 and m["M9"]["access_count"] == 0)
check("chat 1: no API key echoed into the prompt", "sk-test" not in json.dumps(req))

say(at, "又是线性代数，还是难受")
check("chat 2: same-day repeat does not boost again",
      mems(tmp)["M4"]["access_count"] == 2 and mems(tmp)["M4"]["importance_at_last_event"] == 10.0
      and mems(tmp)["M4"]["charge_at_last_event"] == m["M4"]["charge_at_last_event"], mems(tmp)["M4"])
req2 = chat_requests()[-1]
check("chat 2: history is sent along (system + 2 earlier turns + new message)", len(req2["messages"]) == 5, len(req2["messages"]))
check("chat 2: earlier turns are sent as raw text, without memory notes",
      all("[MEMORY NOTES]" not in x["content"] for x in req2["messages"][1:-1]))

before = counts(tmp)
say(at, "i just walked past the lecture hall, no big deal")
sent3 = chat_requests()[-1]["messages"][-1]["content"]
check("chat 3: a casual mention reinforces the memory but does NOT re-open the sting",
      "importance 4.6/10" in note(sent3, "M8") and "sting now 13%" in note(sent3, "M8")
      and "[CURRENT EMOTION] neutral" in sent3, note(sent3, "M8"))
check("chat 3: other memories untouched", {k: v for k, v in counts(tmp).items() if k != "M8"} == {k: v for k, v in before.items() if k != "M8"})
check("look: with the user calm again, the pill returns to the default mood", mood(at) in DEFAULT_MOODS, mood(at))

say(at, "hi there")
before = counts(tmp)
say(at, "really, just hi")
sent4 = chat_requests()[-1]["messages"][-1]["content"]
check("chat 4: no match -> Top-3 most salient active memories, nothing reinforced",
      sent4.count("\n- [") == 3 and counts(tmp) == before, (sent4, counts(tmp)))

say(at, "今天没挂科，一点都不难过")
neg_cn = chat_requests()[-1]["messages"][-1]["content"]
check("emotion: Chinese negated cues stay neutral",
      "[CURRENT EMOTION] neutral" in neg_cn, neg_cn)
say(at, "I'm not sad anymore")
neg_en = chat_requests()[-1]["messages"][-1]["content"]
check("emotion: English negated cues stay neutral",
      "[CURRENT EMOTION] neutral" in neg_en, neg_en)

with open(os.path.join(tmp, "memories.json"), encoding="utf-8") as f:
    archived_data = json.load(f)
for m in archived_data["memories"]:
    if m["id"] == "M4":
        m["emotional_charge"] = 0.8
        m["charge_at_last_event"] = 0.8
        m["peak_charge"] = 0.9
    if m["id"] == "M6":
        m["status"] = "archived"
        m["importance"] = 1.5
        m["importance_at_last_event"] = 1.5
        m["retention"] = 0.15
with open(os.path.join(tmp, "memories.json"), "w", encoding="utf-8") as f:
    json.dump(archived_data, f, ensure_ascii=False, indent=2)
at.run()
say(at, "想喝抹茶拿铁了")
revived = mems(tmp)["M6"]
check("memory: archived M6 is revived by a match",
      revived["status"] == "active" and revived["importance"] >= 2.5,
      revived)

say(at, "hi")
check("look: neutral status follows active negative charge",
      mood(at) == "a little worried 🌧️", mood(at))

before = counts(tmp)
say(at, "下周五有数据库考试，好担心")
m3 = mems(tmp)
new = [v for k, v in m3.items() if k not in before]
check("chat 5: extracted memory saved with arousal and deadline pin",
      len(new) == 1 and new[0]["content"] == "User has a databases exam next Friday" and new[0]["importance"] == 7.0
      and new[0]["arousal"] == 0.8 and new[0]["pin_until_day"] == 100
      and new[0]["valence"] == "negative" and new[0]["keywords"] == ["databases", "数据库", "exam"]
      and new[0]["created_day"] == 90 and new[0]["status"] == "active", new)
check("chat 5: new memory shows in the sidebar right away", expander(at, "databases exam") is not None,
      [e.label for e in at.sidebar.expander])
extr = extraction_requests()
check("chat 5: extraction call is JSON-mode and includes the whole exchange",
      extr and extr[-1].get("response_format") == {"type": "json_object"}
      and "下周五有数据库考试" in extr[-1]["messages"][-1]["content"] and "[fake]" in extr[-1]["messages"][-1]["content"])
check("chat 5: the user is told what Ella will remember", any("Ella will remember" in s.value for s in at.success),
      [s.value for s in at.success])
check("chat 5: one extraction call per message (10 API messages before the duplicate check)",
      len(extr) == 10, len(extr))

count_before_duplicate = len(mems(tmp))
say(at, "数据库考试又想起来了，好担心")
m_duplicate = mems(tmp)
check("duplicate: second database exam extraction reinforces instead of adding",
      len(m_duplicate) == count_before_duplicate,
      (count_before_duplicate, len(m_duplicate)))
db_matches = [m for m in m_duplicate.values()
              if "databases" in " ".join(m.get("keywords", [])).lower()
              or "数据库" in m["content"] or "数据库" in " ".join(m.get("keywords", []))]
check("duplicate: database memory is reinforced and notice is shown",
      len(db_matches) == 1 and db_matches[0]["access_count"] >= 1
      and any("Ella reinforced" in s.value for s in at.success),
      (db_matches, [s.value for s in at.success]))

# manual add + decay button
n_before = len(m3)
ti = widget(at, "text_input", "What should Ella remember?")
ti.set_value("User has a cat named Mochi").run()
widget(at, "button", "Save memory").click().run()
m4 = mems(tmp)
added = [v for k, v in m4.items() if k not in m3]
check("sidebar: manual add saves a memory", len(m4) == n_before + 1 and added[0]["content"] == "User has a cat named Mochi"
      and added[0]["importance"] == 5.0 and added[0]["status"] == "active", added)
check("sidebar: its keywords skip stopwords ('user', 'has')", added and added[0]["keywords"] == ["cat", "named", "mochi"],
      added[0]["keywords"] if added else "not added")
widget(at, "button", "Apply decay now").click().run()
check("sidebar: 'Apply decay now' runs without changing anything on the same day",
      not at.exception and mems(tmp) == m4, str(at.exception))

# --------------------------------------------------------------------------- 2. offline mode (no key)

at2, tmp2 = start(with_key=False)
say(at2, "我今天好累，一想到线性代数挂科就想哭")
off = text(at2.chat_message[-1])
check("offline: falls back to a demo reply, no exception", not at2.exception and "offline demo mode" in off, off + str(at2.exception))
check("offline: the info notice survives the refresh", any("offline demo mode" in i.value for i in at2.info), [i.value for i in at2.info])
check("offline: upset about it again -> 'still feels close'", "still feels close" in off, off)
m = mems(tmp2)
check("offline: retrieval + reinforcement still work without the API", m["M4"]["access_count"] == 1 and m["M4"]["last_accessed"] == 90, m["M4"])
check("look: offline reply is typed out in pieces and arrives intact",
      off.endswith("no DeepSeek key.)") and "I still remember you user cried after failing the Linear Algebra midterm (58/100)." in off, off)
say(at2, "今天挺开心的，运动完了")
check("look: after good news the pill reads 'pleased'", mood(at2) == "pleased 😌", mood(at2))

at5, tmp5 = start(with_key=False)
say(at5, "刚才想起线性代数期中那次")
off2 = text(at5.chat_message[-1])
check("offline: calm mention of a big event -> remembered, sting faded ('settled')", "feels pretty settled" in off2, off2)
say(at5, "hello")
off3 = text(at5.chat_message[-1])
check("offline: nothing matched -> says so, invents no memory", "nothing specific remembered" in off3, off3)

# --------------------------------------------------------------------------- 3. API error

at3, tmp3 = start(with_key=True, mode="error")
say(at3, "hi there")
check("API error: shown to the user and survives the refresh, no crash",
      not at3.exception and any("DeepSeek call failed" in e.value for e in at3.error),
      str(at3.exception) + str([e.value for e in at3.error]))
check("API error: the failed memory check is reported too", any("couldn't check" in w.value for w in at3.warning), [w.value for w in at3.warning])
check("API error: Ella still answers with the demo reply", "offline demo mode" in text(at3.chat_message[-1]))
check("API error: nothing was added to memory", len(mems(tmp3)) == 10)

# --------------------------------------------------------------------------- 4. key typed in the sidebar

at4, tmp4 = start(with_key=False)
widget(at4, "text_input", "DeepSeek API key").set_value("sk-from-sidebar").run()
say(at4, "hi there")
check("sidebar: a pasted API key is picked up", text(at4.chat_message[-1]).startswith("[fake] notes=") and not at4.exception,
      text(at4.chat_message[-1]) + str(at4.exception))
with open(os.path.join(tmp4, "memories.json"), encoding="utf-8") as f:
    check("sidebar: the key is never written to memories.json", "sk-from-sidebar" not in f.read())

# --------------------------------------------------------------------------- 5. idle note (no blocking waits)

IDLE_MSG = "呼啊～... 睡了吗？明天再说吧，大叔我也要休息了～"


def idle_notes(at):
    """Only the rendered note: the <style> block contains the class name as well."""
    return [md.value for md in at.markdown if 'class="ella-idle"' in md.value]


at6, tmp6 = start(with_key=False)
check("idle: nothing is shown on a normal first run", idle_notes(at6) == [], idle_notes(at6))
at6.session_state["last_active_time"] = time.time() - 4 * 3600
at6.run()
shown_idle = idle_notes(at6)
check("idle: a 4-hour gap shows the passive sleepy note once",
      len(shown_idle) == 1 and IDLE_MSG in shown_idle[0], shown_idle)
check("idle: it is a passive aside, not a chat turn (history stays at the greeting)",
      len(at6.chat_message) == 1, [(m.name, text(m)) for m in at6.chat_message])
check("idle: last_active_time is refreshed during the same interaction",
      abs(at6.session_state["last_active_time"] - time.time()) < 10, at6.session_state["last_active_time"])
at6.session_state["idle_gap"] = None
at6.session_state["last_active_time"] = time.time() - (3 * 3600 - 60)
at6.run()
check("idle: 2h59m is still under the 3-hour line, so nothing is shown", idle_notes(at6) == [], idle_notes(at6))
at6.session_state["last_active_time"] = time.time() - 5 * 3600
at6.run()
check("idle: the note survives a rerun instead of flashing once", len(idle_notes(at6)) == 1, idle_notes(at6))
say(at6, "今天没学习，好累")
check("idle: speaking clears the note and Ella still answers",
      not at6.exception and idle_notes(at6) == [] and "offline demo mode" in text(at6.chat_message[-1]),
      str(at6.exception) + str(idle_notes(at6)))
check("idle: the note is never fed back to the model",
      not any(IDLE_MSG in m["content"] for m in at6.session_state["messages"]))

# --------------------------------------------------------------------------- 6. Ella's diary

def diary_entries(tmp_dir):
    path = os.path.join(tmp_dir, "diary.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f).get("entries", [])


def diary_cards(at_inst):
    return [md.value for md in at_inst.tabs[1].markdown if 'class="diary-card"' in md.value]


check("diary UI: 'Read Ella's Diary' tab is present",
      [t.label for t in at.tabs] == ["Chat", "Read Ella's Diary"],
      [t.label for t in at.tabs])

# 6a. Manual button in Read Ella's Diary tab (with LLM + memories.json)
os.environ["DEEPSEEK_API_KEY"] = "sk-test"
FakeDeepSeek.mode = "ok"
diary_btn = [b for b in at.tabs[1].button if b.label == "Write diary entry now"]
check("diary UI: 'Write diary entry now' button exists in diary tab", len(diary_btn) == 1)
diary_btn[0].click().run()
check("diary UI: clicking write diary button runs without exception", not at.exception, str(at.exception))
d_reqs = diary_requests()
check("diary LLM: request includes first-person diary system prompt, recent chats, and JSON memories",
      len(d_reqs) == 1
      and "first-person diary" in d_reqs[0]["messages"][0]["content"]
      and "[RECENT CHAT LOGS]" in d_reqs[0]["messages"][-1]["content"]
      and "下周五有数据库考试" in d_reqs[0]["messages"][-1]["content"]
      and "[CURRENT MEMORIES]" in d_reqs[0]["messages"][-1]["content"]
      and "[M4]" in d_reqs[0]["messages"][-1]["content"],
      d_reqs[0]["messages"][-1]["content"] if d_reqs else "no diary request")
saved_entries = diary_entries(tmp)
check("diary file: entry saved to diary.json with metadata and memory IDs",
      len(saved_entries) == 1
      and saved_entries[0]["day"] == 90
      and saved_entries[0]["source"] == "llm"
      and saved_entries[0]["message_count"] > 0
      and "M4" in saved_entries[0]["memory_ids"]
      and "Dear diary" in saved_entries[0]["entry"],
      saved_entries)
check("diary UI: saved entry is rendered inside the 'Read Ella's Diary' tab",
      len(diary_cards(at)) == 1 and "Dear diary" in diary_cards(at)[0],
      diary_cards(at))
with open(os.path.join(tmp, "chat_logs.json"), encoding="utf-8") as f:
    logged_msgs = json.load(f)["messages"]
check("diary logs: summarized chat logs are marked summarized=True",
      len(logged_msgs) > 0 and all(m["summarized"] for m in logged_msgs),
      logged_msgs[:2])

# 6b. Offline mode diary button
os.environ["DEEPSEEK_API_KEY"] = ""
[b for b in at2.tabs[1].button if b.label == "Write diary entry now"][0].click().run()
offline_entries = diary_entries(tmp2)
check("diary offline: writes offline demo entry to diary.json without exception",
      not at2.exception and len(offline_entries) == 1 and offline_entries[0]["source"] == "offline"
      and ("离线演示模式" in offline_entries[0]["entry"] or "offline demo mode" in offline_entries[0]["entry"]),
      (str(at2.exception), offline_entries))

# 6c. API error while writing diary
os.environ["DEEPSEEK_API_KEY"] = "sk-test"
FakeDeepSeek.mode = "error"
[b for b in at3.tabs[1].button if b.label == "Write diary entry now"][0].click().run()
check("diary error: reports DeepSeek error and does not save broken entry",
      not at3.exception
      and any("writing Ella's diary" in e.value for e in at3.error)
      and diary_entries(tmp3) == [],
      (str(at3.exception), [e.value for e in at3.error], diary_entries(tmp3)))

# 6d. End-of-day automatic rollover & inactivity trigger
at7, tmp7 = start(with_key=True, mode="ok")
diary.append_chat_turn(
    "Yesterday was rough with calculus",
    "Take it easy tonight, okay?",
    day=89,
    path=os.path.join(tmp7, "chat_logs.json"),
    today_date="2020-01-01",
)
at7.run()
rollover_entries = diary_entries(tmp7)
check("diary auto (day rollover): unsummarized previous-day chats trigger diary entry on launch",
      not at7.exception and len(rollover_entries) == 1 and rollover_entries[0]["day"] == 89
      and rollover_entries[0]["date"] == "2020-01-01",
      (str(at7.exception), rollover_entries))

say(at7, "Getting late, heading to bed soon")
at7.session_state["last_active_time"] = time.time() - 4 * 3600
at7.run()
after_idle_entries = diary_entries(tmp7)
check("diary auto (end-of-day idle): long inactivity after chatting triggers Day 90 diary entry",
      not at7.exception and len(after_idle_entries) == 2 and after_idle_entries[1]["day"] == 90,
      (str(at7.exception), after_idle_entries))

# --------------------------------------------------------------------------- 7. Memory Dashboard

at8, tmp8 = start(with_key=False)
dash_subheaders = [s.value for s in at8.sidebar.subheader]
check("dashboard: 'Memory Dashboard' section exists in sidebar",
      "Memory Dashboard" in dash_subheaders, dash_subheaders)
dash_html = "\n".join(md.value for md in at8.sidebar.markdown if 'class="mem-dash"' in md.value)
dash_rows = re.findall(r'<div class="(mem-dash-row[^"]*)">(.*?)</div>\s*(?=<div class="mem-dash-row|</div>)', dash_html, flags=re.S)
check("dashboard: shows top 5 memories by importance with emotional_charge",
      len(dash_rows) == 5
      and "grandmother" in dash_rows[0][1] and "8.8" in dash_rows[0][1] and "0.20" in dash_rows[0][1]
      and "Linear Algebra midterm" in dash_rows[1][1] and "8.5" in dash_rows[1][1] and "0.02" in dash_rows[1][1]
      and "Data Structures final" in dash_rows[2][1]
      and "winter hiking trip" in dash_rows[3][1] and "6.0" in dash_rows[3][1] and "0.60" in dash_rows[3][1]
      and "spilled coffee" in dash_rows[4][1],
      dash_html[:500])
check("dashboard: midterm failure (high importance, low charge) is highlighted blue and labeled",
      dash_rows[1][0] == "mem-dash-row faded"
      and "Remembered, but the sting faded" in dash_rows[1][1],
      dash_rows[1])
check("dashboard: high-charge memory (M7) is not labeled sting-faded",
      dash_rows[3][0] == "mem-dash-row"
      and "Remembered, but the sting faded" not in dash_rows[3][1],
      dash_rows[3])
check("dashboard: blue highlight CSS is injected",
      "#3b82f6" in "\n".join(md.value for md in at8.markdown if "<style>" in md.value))

# When M4 is triggered with matching emotion in `at`, its charge rises >= 0.30 so the faded badge clears
at_dash_html = "\n".join(md.value for md in at.sidebar.markdown if 'class="mem-dash"' in md.value)
at_m4_row = [
    cls for cls, body in re.findall(r'<div class="(mem-dash-row[^"]*)">(.*?)</div>\s*(?=<div class="mem-dash-row|</div>)', at_dash_html, flags=re.S)
    if "Linear Algebra midterm" in body
]
check("dashboard: reactivating midterm failure clears the faded-sting highlight",
      at_m4_row == ["mem-dash-row"], at_m4_row)

# --------------------------------------------------------------------------- 8. personalized clean layout

style_css = "\n".join(md.value for md in at8.markdown if "<style>" in md.value)
check("layout: Newsreader + Plus Jakarta Sans typography and sage theme tokens injected",
      "Newsreader" in style_css and "Plus Jakarta Sans" in style_css and "--accent-sage" in style_css and "prefers-reduced-motion" in style_css)
widget(at8, "text_input", "Your name (optional)").set_value("Zac").run()
header_html = "\n".join(md.value for md in at8.markdown if 'class="ella-header"' in md.value)
check("layout: personalized user name appears in companion header greeting",
      not at8.exception and "for Zac" in header_html and "Day 90 together" in header_html,
      (str(at8.exception), header_html))

for t in (tmp, tmp2, tmp3, tmp4, tmp5, tmp6, tmp7, tmp8):
    while t in sys.path:
        sys.path.remove(t)
    shutil.rmtree(t, ignore_errors=True)
server.shutdown()
print(f"\n{sum(RESULTS)}/{len(RESULTS)} checks passed" + ("" if all(RESULTS) else "  -- SOME FAILED"))
sys.exit(0 if all(RESULTS) else 1)