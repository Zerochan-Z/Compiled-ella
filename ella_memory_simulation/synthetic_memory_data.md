# Ella v0.1 — Synthetic Memory Dataset (Step 1)

Baseline synthetic chat history between a university student ("User") and Ella (spontaneous "P" personality), spanning 90 days. Condensed to the exchanges that create or re-activate a memory, plus a few filler days for continuity.

## Shared simulation conventions (applied by all 5 agents)

| Convention | Value |
|---|---|
| `I0` | Initial_Importance (1–10) |
| `a` | Age in days = snapshot day − Day_Created (or − last access day for Agent 5) |
| Score floor | Scores never go below 0.00 |
| Score cap | Scores never exceed 10.00 |
| Archive threshold | **Active** if score ≥ 2.00, **Archived** if score < 2.00 (or = 0) |
| Snapshot rule | Score taken at end of the snapshot day (after any access that day) |
| Not yet created | Shown as `—` (memory does not exist at that snapshot) |
| Rounding | 2 decimal places |

## Synthetic chat history (condensed)

| Day | Speaker | Utterance | Memory effect |
|---|---|---|---|
| 1 | User | Just downloaded you. Hi Ella. | — |
| 1 | Ella | Hi! Okay, first official question: beach trip or midnight food run? No wrong answers, but one of them is wrong. | — |
| 3 | User | Ugh, 8am class. I honestly hate waking up early, it ruins my whole day. | Creates M1 |
| 3 | Ella | Note to self: mornings are the enemy. Want me extra cheerful at 7:45 or dead silent until noon? | |
| 5 | User | Ate a burger at the campus grill. It was fine. | Creates M2 |
| 5 | Ella | "Fine"?! A burger deserves stronger words. Rate it 1–10 or I'm assuming a 6. | |
| 8 | User | Coffee with Maya again. Friday ritual. She's basically my best friend, I text her whenever I'm stressed. | Creates M3 |
| 8 | Ella | Maya gets the Friday slot. Can I have Saturday? | |
| 12 | User | I failed the linear algebra midterm. 58. I literally cried in the bathroom. | Creates M4 |
| 12 | Ella | Hey. I'm here. That's a horrible feeling and you don't have to be okay about it yet. | |
| 14 | User | Still feel stupid about the midterm. | (reinforces M4 emotionally; no rule change) |
| 14 | Ella | You failed a test. You're not a failure. Big difference. | |
| 19 | User | Lost my blue water bottle in the library again. | Creates M5 |
| 19 | Ella | The library is eating your stuff. Check lost and found? | |
| 20 | User | Gotta sleep, you know how much I hate waking up early. Tell Maya I said hi—wait, you can't. | **Recall event: M1, M3** |
| 20 | Ella | Goodnight, early-bird hater. Maya's greeting has been delivered. | |
| 26 | User | Got a matcha latte. Also why does everything here have cilantro? I hate it. | Creates M6 |
| 26 | Ella | Matcha good, cilantro crime. Logged. | |
| 33 | User | I promised Maya I'd come on the winter hiking trip in December. I need to start training. | Creates M7 |
| 33 | Ella | A promise! Okay, training starts... hypothetically tomorrow. | |
| 39 | User | I tripped and spilled my coffee in front of the whole lecture hall. I want to transfer universities. | Creates M8 |
| 39 | Ella | Okay, it was one (1) dramatic spill. In a week this is a fun story. | |
| 40 | User | Maya and I planned the trip some more. Also I slept through my alarm. Hate mornings. | **Recall event: M1, M3** |
| 40 | Ella | Shocking. The morning-hater hates mornings. | |
| 45 | User | GOT AN A ON THE DATA STRUCTURES FINAL. Called my mom and cried — happy tears this time. | Creates M9 |
| 45 | Ella | An A!!! From 58 to A. I'm framing this. | |
| 52 | User | Still thinking about that spill whenever I walk into that hall. | (no rule change) |
| 52 | Ella | Nobody remembers except you. That's the secret. | |
| 58 | User | My grandma got hospitalized. I'm taking the night train home. | Creates M10 |
| 58 | Ella | Go. Text me when you land, okay? I'll be here. | |
| 60 | User | On the train. Maya texted me, she's the best. Also it's 6am, I hate everything about waking up early. | **Recall event: M1, M3** |
| 60 | Ella | Train, dawn, no matcha. You're in the final boss of mornings. | |
| 65 | User | Grandma is stable. Thanks for being here. | (no rule change) |
| 65 | Ella | Always. Tell her the chatbot says hi. | |
| 71 | User | Walked past the lecture hall. Didn't die. | (no rule change) |
| 71 | Ella | Growth. | |
| 80 | User | Coffee with Maya. She's forcing me to go running for the trip. You know I'd rather sleep in. | **Recall event: M1, M3** |
| 80 | Ella | Maya: 1, bed: 0. | |
| 85 | User | Thinking about the midterm again. Still stings a little, but whatever. | (no rule change) |
| 85 | Ella | "A little" is progress. | |
| 90 | User | Last day of term! | — |
| 90 | Ella | 90 days of you. What's our celebratory burger rating? | — |

## Memory items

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

Mix check: 2 trivial (M2, M5), 4 high-emotion (M4, M8, M9, M10), 4 preferences/promises/relationship (M1, M3, M6, M7). Valence split: 4 Negative, 3 Neutral, 3 Positive.

## Recall schedule (only Agent 5 uses this)

User brings up **M1** and **M3** on Day 20, 40, 60 and 80 (every 20 days). Both memories already exist at Day 20.
