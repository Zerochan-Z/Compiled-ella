"""
Ella v0.1 - reference memory engine (decay logic only).

One memory = one JSON-serialisable dict (see new_memory()).
Three quantities are tracked separately on purpose:
  importance      WHAT is worth remembering (decays slowly, by tier)
  retention       HOW EASILY it comes back (Ebbinghaus curve, stability set by emotion + importance)
  emotional_charge HOW IT FEELS to remember (decays fast, so the sting fades)
"""

import math

CONFIG = {
    "base_stability_days": 30.0,      # Ebbinghaus S for a plain medium memory
    "emotion_factor": {"negative": 2.0, "positive": 1.5, "neutral": 0.75},
    "importance_factor": {"high": 3.0, "medium": 1.0, "low": 0.25},     # >7 / 4-7 / <4
    "tier_rate_per_15d": {"high": 0.1, "medium": 1.0, "low": 4.0},
    "access_boost": 2.0,              # +importance when the user brings it up
    "stability_growth": 1.8,          # each recall multiplies stability (spacing effect)
    "max_stability_days": 3650.0,
    "charge_half_life_days": {"negative": 21, "positive": 35, "neutral": 14},
    "charge_bump_on_access": 0.3,
    "archive_importance": 2.0,        # below this -> not surfaced spontaneously
    "archive_retention": 0.20,
}


def _tier(i0):
    return "high" if i0 > 7 else ("medium" if i0 >= 4 else "low")


def new_memory(memory_id, content, initial_importance, valence, emotion_tags, day_created,
               entities=None, promise=None):
    """Template for a single memory record in Ella's database."""
    i0 = max(1.0, min(10.0, float(initial_importance)))
    peak = i0 / 10.0 if valence in ("negative", "positive") else 0.2
    return {
        "id": memory_id,
        "content": content,
        "day_created": day_created,
        "importance": {
            "initial": i0,
            "tier": _tier(i0),
            "value_at_last_event": i0,       # importance right after creation / last access
            "current": i0,                   # recomputed by update(); idempotent
        },
        "emotion": {
            "valence": valence,                                  # negative | positive | neutral
            "tags": emotion_tags,
            "peak_charge": round(peak, 2),                        # 0-1, at the time it happened
            "charge_at_last_event": round(peak, 2),
            "current_charge": round(peak, 2),                     # 0-1, how it feels NOW
        },
        "decay": {
            "stability_days": CONFIG["base_stability_days"]
            * CONFIG["emotion_factor"][valence]
            * CONFIG["importance_factor"][_tier(i0)],
            "last_event_day": day_created,       # creation or most recent access
            "access_count": 0,
        },
        "lifecycle": {
            "status": "active",                  # active | archived | forgotten
            "archived_day": None,
            "pin_until": None,                   # promises / deadlines never decay while set
        },
        "meta": {
            "entities": entities or [],
            "promise": promise,                  # e.g. {"what": "hiking trip", "due_day": 120}
            "confidence": 0.9,
        },
    }


def on_access(memory, today):
    """User brought the memory up: reinforce it and reset its decay timer."""
    c = CONFIG
    imp, d, e, life = memory["importance"], memory["decay"], memory["emotion"], memory["lifecycle"]
    pinned = life["pin_until"] is not None and today <= life["pin_until"]
    age = 0 if pinned else max(0, today - d["last_event_day"])
    # decay up to today first, so the result does not depend on how often update() ran
    decayed = max(0.0, imp["value_at_last_event"] - c["tier_rate_per_15d"][imp["tier"]] * age / 15)
    imp["value_at_last_event"] = min(10.0, decayed + c["access_boost"])
    imp["current"] = imp["value_at_last_event"]
    d["stability_days"] = min(c["max_stability_days"], d["stability_days"] * c["stability_growth"])
    d["last_event_day"] = today
    d["access_count"] += 1
    charge_now = e["charge_at_last_event"] * math.exp(-age / c["charge_half_life_days"][e["valence"]])
    e["charge_at_last_event"] = round(min(e["peak_charge"], charge_now + c["charge_bump_on_access"]), 3)
    e["current_charge"] = e["charge_at_last_event"]


def update(memory, today):
    """Nightly job: recompute decayed values from the last event and refresh status.

    Idempotent: calling it once at Day 90 gives the same result as calling it every day,
    because everything is derived from `age`, never from the previous output.
    Returns the effective score (importance x retention).
    """
    c = CONFIG
    imp, d, e, life = memory["importance"], memory["decay"], memory["emotion"], memory["lifecycle"]
    pinned = life["pin_until"] is not None and today <= life["pin_until"]
    age = 0 if pinned else today - d["last_event_day"]

    imp["current"] = max(0.0, imp["value_at_last_event"]
                         - c["tier_rate_per_15d"][imp["tier"]] * age / 15)
    retention = math.exp(-age / d["stability_days"])
    e["current_charge"] = round(e["charge_at_last_event"]
                                * math.exp(-age / c["charge_half_life_days"][e["valence"]]), 3)

    if imp["current"] >= c["archive_importance"] and retention >= c["archive_retention"]:
        life["status"] = "active"
    elif imp["current"] > 0 and retention > 0.02:
        life["status"] = "archived"            # not gone: can still be recalled if the user mentions it
    else:
        life["status"] = "forgotten"           # candidate for deletion / summarisation
        if life["archived_day"] is None:
            life["archived_day"] = today
    return imp["current"] * retention


if __name__ == "__main__":
    # Minimal demo: one high-emotion memory, no access, scored at Day 30 / 60 / 90.
    m = new_memory("M4", "User cried after failing the Linear Algebra midterm (58/100)",
                   9, "negative", ["shame", "sadness"], 12, entities=["Linear Algebra", "midterm"])
    for day in (30, 60, 90):
        score = update(m, day)
        print(day, round(score, 2), round(m["importance"]["current"], 2),
              round(m["emotion"]["current_charge"], 3), m["lifecycle"]["status"])
