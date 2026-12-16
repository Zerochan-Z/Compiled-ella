# Ella v0.1 — Memory Decay Simulation Report

**Date**: 2026-12-09
**Scope**: 90-day synthetic chat history, 10 memories, 5 decay rules simulated in parallel by 5 sub-agents, plus a tested hybrid proposal.

Files in this folder:
- `synthetic_memory_data.md` — Step 1 dataset (chat history + memory items)
- `Ella_v0.1_memory_decay_report.md` — this report
- `ella_memory_engine.py` — runnable reference implementation of the recommended rule

---

## 1. Step 1 — Synthetic data

### 1.1 Memory items

| ID | Content | Initial_Importance | Emotion_Tag | Valence | Category | Day_Created |
|---|---|---|---|---|---|---|
| M1 | User hates waking up early; 8am classes ruin their day | 5 | irritation | Negative | Preference | 3 |
| M2 | User ate a burger at the campus grill ("it was fine") | 2 | neutral | Neutral | Trivial | 5 |
| M3 | User's best friend is Maya; Friday coffee ritual; texts her when stressed | 6 | warmth / trust | Positive | Relationship | 8 |
| M4 | User cried after failing the Linear Algebra midterm (58/100) | 9 | shame / sadness | Negative | High-emotion | 12 |
| M5 | User lost their blue water bottle in the library | 2 | neutral | Neutral | Trivial | 19 |
| M6 | User loves matcha lattes and hates cilantro | 4 | mild like / dislike | Neutral | Preference | 26 |
| M7 | User promised Maya to join the winter hiking trip in December and to train for it | 6 | hope / commitment | Positive | Promise | 33 |
| M8 | User tripped and spilled coffee in front of the whole lecture hall | 6 | embarrassment | Negative | High-emotion | 39 |
| M9 | User got an A on the Data Structures final and called mom with happy tears | 8 | joy / pride | Positive | High-emotion | 45 |
| M10 | User's grandmother was hospitalized; user took a night train home | 9 | worry / grief | Negative | High-emotion | 58 |

Mix: 2 trivial (M2, M5), 4 high-emotion (M4, M8, M9, M10), 4 preferences / promises / relationship (M1, M3, M6, M7).

### 1.2 Chat history (condensed to memory-relevant exchanges)

| Day | User says | Ella says | Effect |
|---|---|---|---|
| 1 | Just downloaded you. Hi Ella. | Hi! Okay, first official question: beach trip or midnight food run? No wrong answers, but one of them is wrong. | — |
| 3 | Ugh, 8am class. I honestly hate waking up early, it ruins my whole day. | Note to self: mornings are the enemy. Want me extra cheerful at 7:45 or dead silent until noon? | Creates M1 |
| 5 | Ate a burger at the campus grill. It was fine. | "Fine"?! A burger deserves stronger words. Rate it 1–10 or I'm assuming a 6. | Creates M2 |
| 8 | Coffee with Maya again. Friday ritual. She's basically my best friend, I text her whenever I'm stressed. | Maya gets the Friday slot. Can I have Saturday? | Creates M3 |
| 12 | I failed the linear algebra midterm. 58. I literally cried in the bathroom. | Hey. I'm here. That's a horrible feeling and you don't have to be okay about it yet. | Creates M4 |
| 14 | Still feel stupid about the midterm. | You failed a test. You're not a failure. Big difference. | — |
| 19 | Lost my blue water bottle in the library again. | The library is eating your stuff. Check lost and found? | Creates M5 |
| 20 | Gotta sleep, you know how much I hate waking up early. Tell Maya I said hi—wait, you can't. | Goodnight, early-bird hater. Maya's greeting has been delivered. | Recall M1, M3 |
| 26 | Got a matcha latte. Also why does everything here have cilantro? I hate it. | Matcha good, cilantro crime. Logged. | Creates M6 |
| 33 | I promised Maya I'd come on the winter hiking trip in December. I need to start training. | A promise! Okay, training starts... hypothetically tomorrow. | Creates M7 |
| 39 | I tripped and spilled my coffee in front of the whole lecture hall. I want to transfer universities. | Okay, it was one (1) dramatic spill. In a week this is a fun story. | Creates M8 |
| 40 | Maya and I planned the trip some more. Also I slept through my alarm. Hate mornings. | Shocking. The morning-hater hates mornings. | Recall M1, M3 |
| 45 | GOT AN A ON THE DATA STRUCTURES FINAL. Called my mom and cried — happy tears this time. | An A!!! From 58 to A. I'm framing this. | Creates M9 |
| 52 | Still thinking about that spill whenever I walk into that hall. | Nobody remembers except you. That's the secret. | — |
| 58 | My grandma got hospitalized. I'm taking the night train home. | Go. Text me when you land, okay? I'll be here. | Creates M10 |
| 60 | On the train. Maya texted me, she's the best. Also it's 6am, I hate everything about waking up early. | Train, dawn, no matcha. You're in the final boss of mornings. | Recall M1, M3 |
| 65 | Grandma is stable. Thanks for being here. | Always. Tell her the chatbot says hi. | — |
| 71 | Walked past the lecture hall. Didn't die. | Growth. | — |
| 80 | Coffee with Maya. She's forcing me to go running for the trip. You know I'd rather sleep in. | Maya: 1, bed: 0. | Recall M1, M3 |
| 85 | Thinking about the midterm again. Still stings a little, but whatever. | "A little" is progress. | — |
| 90 | Last day of term! | 90 days of you. What's our celebratory burger rating? | — |

---

## 2. Shared simulation conventions

| Convention | Value |
|---|---|
| Age `a` | snapshot day − Day_Created (Agent 5: − last access day) |
| Floor / cap | 0.00 / 10.00, rounded to 2 decimals |
| Archive threshold | **Active** if score ≥ 2.00, **Archived** if score < 2.00 |
| Snapshot | End of the snapshot day (after any access that day) |
| Not yet created | `—` |

Rule-specific constants chosen by the team lead so the five rules are comparable:
- Agent 2: stability constant S = 40 days (`I = I0 × exp(−a/40)`)
- Agent 3: rate multiplier k = 0.1 (I0 > 7), 1.0 (4–7), 4.0 (< 4)
- Agent 4: decay multiplier m = 0.5 (Negative), 2.0 (Neutral), 1.0 (Positive — the brief did not specify positive, so normal speed was assumed)
- Agent 5: base linear decay, +2 and timer reset on Day 20 / 40 / 60 / 80 for M1 and M3

---

## 3. Step 2/3 — Consolidated comparison table

Each cell = **Importance Score + Status**. `A` = Active, `X` = Archived, `—` = memory not yet created.
Columns: **Lin** = Linear, **Ebb** = Ebbinghaus, **Imp** = Importance-Weighted, **Emo** = Emotion-Biased, **Acc** = Access-Reinforced.

| ID | Memory | I0 | Lin | Ebb | Imp | Emo | Acc | Lin | Ebb | Imp | Emo | Acc | Lin | Ebb | Imp | Emo | Acc |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| | **Day 30** → | | | | | | | **Day 60** → | | | | | | **Day 90** → | | | | |
| M1 | Hates waking up early | 5 | 3.20 A | 2.55 A | 3.20 A | 4.10 A | 5.20 A | 1.20 X | 1.20 X | 1.20 X | 3.10 A | 7.20 A | 0.00 X | 0.57 X | 0.00 X | 2.10 A | 7.20 A |
| M2 | Ate a burger | 2 | 0.33 X | 1.07 X | 0.00 X | 0.00 X | 0.33 X | 0.00 X | 0.51 X | 0.00 X | 0.00 X | 0.00 X | 0.00 X | 0.24 X | 0.00 X | 0.00 X | 0.00 X |
| M3 | Maya = best friend | 6 | 4.53 A | 3.46 A | 4.53 A | 4.53 A | 6.53 A | 2.53 A | 1.64 X | 2.53 A | 2.53 A | 8.53 A | 0.53 X | 0.77 X | 0.53 X | 0.53 X | 8.53 A |
| M4 | Cried after failing midterm | 9 | 7.80 A | 5.74 A | 8.88 A | 8.40 A | 7.80 A | 5.80 A | 2.71 A | 8.68 A | 7.40 A | 5.80 A | 3.80 A | 1.28 X | 8.48 A | 6.40 A | 3.80 A |
| M5 | Lost water bottle | 2 | 1.27 X | 1.52 X | 0.00 X | 0.53 X | 1.27 X | 0.00 X | 0.72 X | 0.00 X | 0.00 X | 0.00 X | 0.00 X | 0.34 X | 0.00 X | 0.00 X | 0.00 X |
| M6 | Matcha / hates cilantro | 4 | 3.73 A | 3.62 A | 3.73 A | 3.47 A | 3.73 A | 1.73 X | 1.71 X | 1.73 X | 0.00 X | 1.73 X | 0.00 X | 0.81 X | 0.00 X | 0.00 X | 0.00 X |
| M7 | Promised Maya hiking trip | 6 | — | — | — | — | — | 4.20 A | 3.05 A | 4.20 A | 4.20 A | 4.20 A | 2.20 A | 1.44 X | 2.20 A | 2.20 A | 2.20 A |
| M8 | Tripped in lecture hall | 6 | — | — | — | — | — | 4.60 A | 3.55 A | 4.60 A | 5.30 A | 4.60 A | 2.60 A | 1.68 X | 2.60 A | 4.30 A | 2.60 A |
| M9 | A on Data Structures final | 8 | — | — | — | — | — | 7.00 A | 5.50 A | 7.90 A | 7.00 A | 7.00 A | 5.00 A | 2.60 A | 7.70 A | 5.00 A | 5.00 A |
| M10 | Grandma hospitalized | 9 | — | — | — | — | — | 8.87 A | 8.56 A | 8.99 A | 8.93 A | 8.87 A | 6.87 A | 4.04 A | 8.79 A | 7.93 A | 6.87 A |

(Markdown has no native grouped headers, so the Day 30 / 60 / 90 groups are marked with the bold row above.)

### Active memories per rule

| Rule | Day 30 (of 6) | Day 60 (of 10) | Day 90 (of 10) | Day-90 survivors |
|---|---|---|---|---|
| Linear | 4 | 6 | 5 | M4, M7, M8, M9, M10 |
| Ebbinghaus | 4 | 5 | 2 | M9, M10 |
| Importance-Weighted | 4 | 6 | 5 | M4, M7, M8, M9, M10 |
| Emotion-Biased | 4 | 7 | 6 | M1, M4, M7, M8, M9, M10 |
| Access-Reinforced | 4 | 7 | 7 | M1, M3, M4, M7, M8, M9, M10 |

### Access log (Agent 5)

| ID | Access day | Score before access | Score after +2 (timer reset) |
|---|---|---|---|
| M1 | 20 | 3.87 | 5.87 |
| M1 | 40 | 4.53 | 6.53 |
| M1 | 60 | 5.20 | 7.20 |
| M1 | 80 | 5.87 | 7.87 |
| M3 | 20 | 5.20 | 7.20 |
| M3 | 40 | 5.87 | 7.87 |
| M3 | 60 | 6.53 | 8.53 |
| M3 | 80 | 7.20 | 9.20 |

### Verification

All five agents' tables were cross-checked against an independent Python calculation made by the team lead before the agents reported. Every one of the 130 scored cells matched to two decimals.

### What each rule does to the dataset

| Rule | Trivia (M2, M5, M6) | Big emotional events (M4, M10) | Best friend Maya (M3) | Main failure |
|---|---|---|---|---|
| Linear | Gone on schedule | Fades steadily: M4 7.80 → 3.80 | Archived at Day 90 (0.53) | Blind to emotion and to repetition |
| Ebbinghaus | Gone within ~2 weeks | M4 archived at Day 90 (1.28) | Archived at Day 60 (1.64) | Too aggressive: 8 of 10 memories gone by Day 90, including the grandmother |
| Importance-Weighted | Instantly (k = 4) | Nearly frozen: M4 8.48 at Day 90 | Archived at Day 90 | The sting never fades; ignores emotion and repetition |
| Emotion-Biased | Instantly (m = 2) | Slow fade: M4 6.40 at Day 90 | Archived at Day 90 | Negative bias is too broad: "hates mornings" (M1) outlives "Maya is my best friend" (M3) |
| Access-Reinforced | Same as linear | Same as linear (never recalled) | Grows: 6 → 8.53 | Unrecalled emotional events fade like anything else |

Dataset caveat: with an archive threshold of 2.00 and I0 = 2, the two trivial memories are archived immediately under all five rules, so "trivia lingers briefly, then goes" is only visible through M6 (I0 = 4). For Ella, trivia should be stored with I0 around 3–4 or the archive threshold should sit near 1.

---

## 4. Step 4 — Recommendation for Ella v0.1

### Q1. Which rule is the most human-like?

**No single rule is human-like; Emotion-Biased is the closest, and it needs one mechanism from Access-Reinforced and one change of its own.**

- Humans forget trivia fast and keep emotional events: Emotion-Biased is the only single rule that does both by design (6 of 10 alive at Day 90, all four negative memories retained, all trivia gone). That makes it the best base.
- But it has two problems. (1) It keeps the *feeling* as strong as the *memory*: M4 sits at 6.40 at Day 90, so Ella would react to the failed midterm in December as if it happened yesterday. In people the event is remembered while the sting fades. (2) It ignores use: the user talks about Maya constantly, yet "Maya is my best friend" is archived at Day 90.
- Access-Reinforced supplies the missing half. In memory research, rehearsal is the main reason some things stay vivid; it is the only rule under which M1 and M3 get stronger (5 → 7.20, 6 → 8.53).
- Ebbinghaus has the right *shape* (fast, then slow) but the wrong constants and no emotion term; Importance-Weighted gets survival right but freezes affect.

The design conclusion: importance should decide *whether* something is remembered, emotion should decide *how fast it fades*, access should decide *what gets refreshed*, and emotional charge must be stored separately from importance so it can fade on its own.

### Q2. Combined logic

```json
{
  "config": {
    "base_stability_days": 30.0,
    "emotion_factor": { "negative": 2.0, "positive": 1.5, "neutral": 0.75 },
    "importance_factor": { "high": 3.0, "medium": 1.0, "low": 0.25 },
    "tier_rate_per_15d": { "high": 0.1, "medium": 1.0, "low": 4.0 },
    "access_boost": 2.0,
    "stability_growth": 1.8,
    "max_stability_days": 3650.0,
    "charge_half_life_days": { "negative": 21, "positive": 35, "neutral": 14 },
    "charge_bump_on_access": 0.3,
    "archive_importance": 2.0,
    "archive_retention": 0.20
  },
  "logic": {
    "stability_days_at_creation": "base_stability_days * emotion_factor[valence] * importance_factor[tier]",
    "tier": "high if initial_importance > 7, medium if 4-7, low if < 4",
    "age": "today - last_event_day (0 while pinned)",
    "importance": "max(0, value_at_last_event - tier_rate * age / 15)",
    "retention": "exp(-age / stability_days)",
    "emotional_charge": "charge_at_last_event * exp(-age / charge_half_life_days[valence])",
    "effective_score": "importance * retention",
    "on_access": "importance += access_boost (cap 10); stability_days *= stability_growth; charge = min(peak, charge + bump); last_event_day = today",
    "status": "active if importance >= 2 and retention >= 0.2; archived if importance > 0 and retention > 0.02; else forgotten"
  }
}
```

What each borrowed piece contributes:
1. **Ebbinghaus curve** (Agent 2) for `retention`: fast at first, then slow.
2. **Emotion-Biased** (Agent 4) sets the curve's stability: negative events get 2.0×, positive 1.5×, neutral 0.75×.
3. **Importance-Weighted** (Agent 3) sets how fast `importance` drains: high tier 0.1, medium 1.0, low 4.0 points per 15 days. This is what deletes trivia.
4. **Access-Reinforced** (Agent 5) for recall: +2 importance, timer reset, and each recall also multiplies stability by 1.8 so repeatedly discussed things become progressively harder to forget.
5. **New: a separate `emotional_charge`** with a short half-life (21 days for negative, 35 for positive). This is what lets the embarrassment fade while the event is still remembered.
6. **New: `pin_until`** so promises and deadlines (M7) do not decay before they are due.

### Hybrid rule run on the same dataset

`eff` = effective score, `imp` = importance, `chg` = emotional charge (0–1).

| ID | Day 30 | Day 60 | Day 90 |
|---|---|---|---|
| M1 hates early mornings (recalled) | eff 4.74, imp 5.20, chg 0.31, active | eff 7.20, imp 7.20, chg 0.49, active | eff 7.09, imp 7.20, chg 0.30, active |
| M2 burger | forgotten | forgotten | forgotten |
| M3 Maya (recalled) | eff 5.77, imp 6.53, chg 0.45, active | eff 8.53, imp 8.53, chg 0.60, active | eff 8.35, imp 8.53, chg 0.45, active |
| M4 failed midterm | eff 8.03, imp 8.88, chg 0.38, active | eff 6.65, imp 8.68, chg 0.09, active | eff 5.50, imp 8.48, chg 0.02, active |
| M5 water bottle | forgotten | forgotten | forgotten |
| M6 matcha / cilantro | eff 3.13, imp 3.73, chg 0.15, active | eff 0.38, imp 1.73, archived | forgotten |
| M7 hiking promise | — | eff 2.31, imp 4.20, chg 0.28, active | eff 0.62, imp 2.20, chg 0.12, active |
| M8 lecture-hall spill | — | eff 3.24, imp 4.60, chg 0.22, active | eff 1.11, imp 2.60, chg 0.05, active |
| M9 A on final | — | eff 7.07, imp 7.90, chg 0.52, active | eff 5.52, imp 7.70, chg 0.22, active |
| M10 grandma hospitalized | — | eff 8.89, imp 8.99, chg 0.82, active | eff 7.36, imp 8.79, chg 0.20, active |

Read-out:
- Trivia is gone within days; the medium-tier preference M6 fades in about a month.
- M4 and M8 are still remembered at Day 90 (importance 8.48 and 2.60) but barely felt any more (charge 0.02 and 0.05). That is the "remembered, but the sting has faded" behaviour.
- The memories the user keeps bringing up (M1, M3) grow and stabilise instead of decaying.

Things to tune before shipping (found while testing):
- Recalled memories hit the importance cap of 10 quickly. A fixed smaller boost is not the answer: when this was tested in the Streamlit app (`../ella_app/memory_manager.py`), a +1.0 boost let 20-day recalls lose ground to decay (M3 ended at 4.53 instead of 8.53). What works is scaling the reinforcement by the gap since the last recall: full +2.0 after 20 days or more, almost nothing for a next-day mention.
- A negative *preference* ("hates mornings") gets the same protection as a negative *event* (grandma). Adding an `arousal` field (event vs. opinion) and letting protection depend on it would fix this.
- M7 is a promise and should be pinned (`pin_until`) rather than left to decay to the edge of the archive threshold.

### Q3. Memory record template

Python dictionary (also valid JSON once serialised):

```python
memory = {
    "id": "M4",
    "content": "User cried after failing the Linear Algebra midterm (58/100)",
    "day_created": 12,
    "importance": {
        "initial": 9.0,                  # never changes; sets the tier
        "tier": "high",                  # high (>7) | medium (4-7) | low (<4)
        "value_at_last_event": 9.0,      # importance right after creation / last access
        "current": 8.48,                 # recomputed by the nightly update
    },
    "emotion": {
        "valence": "negative",           # negative | positive | neutral
        "tags": ["shame", "sadness"],
        "arousal": 0.9,                  # 0-1, event intensity (reserved for tuning)
        "peak_charge": 0.9,              # how strongly it was felt when it happened
        "charge_at_last_event": 0.9,
        "current_charge": 0.02,          # how strongly it is felt now
    },
    "decay": {
        "stability_days": 180.0,         # Ebbinghaus S; grows on each access
        "last_event_day": 12,            # creation day or most recent access
        "access_count": 0,
    },
    "lifecycle": {
        "status": "active",              # active | archived | forgotten
        "archived_day": None,
        "pin_until": None,               # day until which the memory is frozen (promises)
    },
    "meta": {
        "entities": ["Linear Algebra", "midterm"],
        "promise": None,                 # {"what": "hiking trip", "due_day": 120}
        "confidence": 0.9,
    },
}
```

The runnable version is `ella_memory_engine.py` (`new_memory`, `on_access`, `update`). It was checked for: identical results whether it runs nightly or only on demand, agreement with the table above, and a pinned promise staying at full importance.

---

> Synthetic data and simulation only. The constants are starting points to be tuned against real interaction logs; the psychological terms used here (rehearsal, fading affect) are design rationale, not validated modelling of any individual.
