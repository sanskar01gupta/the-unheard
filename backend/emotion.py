"""Small, rules-only emotional state contract for the hackathon MVP.

No model, no clinical scoring. It normalises two self-reported snapshots:

    State A: emotion + intensity at the start
    State B: emotion + intensity + optional felt changes at the end

The comparison is deliberately conservative: it never calls a session improved
when the final intensity is higher, and a "same as before" answer cannot be
turned into a success claim.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

EMOTIONS: List[Tuple[str, str]] = [
    ("sad", "Sad"),
    ("frustrated", "Frustrated"),
    ("anxious", "Anxious"),
    ("lonely", "Lonely"),
    ("overwhelmed", "Overwhelmed"),
    ("confused", "Confused"),
    ("guilty", "Guilty"),
    ("exhausted", "Exhausted"),
    ("empty", "Empty"),
    ("other", "Other"),
]

FEELINGS: List[Tuple[str, str]] = [
    ("lighter", "Lighter"),
    ("calmer", "Calmer"),
    ("more_hopeful", "More hopeful"),
    ("understood", "Understood"),
    ("same_as_before", "Same as before"),
]

EMOTION_LABELS = dict(EMOTIONS)
FEELING_LABELS = dict(FEELINGS)
POSITIVE_FEELINGS = {"lighter", "calmer", "more_hopeful", "understood"}

INITIAL_PROMPT = "How are you feeling right now?"
FINAL_PROMPT = "How are you feeling now, after sharing everything?"


def _emotion_key(value: Any) -> str:
    key = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    return key if key in EMOTION_LABELS else ""


def _feeling_key(value: Any) -> str:
    key = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    return key if key in FEELING_LABELS else ""


def _intensity(value: Any) -> Optional[int]:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 1 <= number <= 10 else None


def normalise_state(
    value: Optional[Dict[str, Any]],
    *,
    stage: str = "",
) -> Dict[str, Any]:
    """Return a safe snapshot. Invalid input is explicit, never guessed."""
    raw = value if isinstance(value, dict) else {}
    emotion = _emotion_key(raw.get("emotion"))
    intensity = _intensity(raw.get("intensity"))
    valid = bool(emotion and intensity is not None)

    custom = str(raw.get("custom_emotion") or "").strip()[:40]
    label = EMOTION_LABELS.get(emotion, "")
    if emotion == "other" and custom:
        label = custom

    feelings: List[str] = []
    raw_feelings = raw.get("feelings")
    if isinstance(raw_feelings, list):
        for item in raw_feelings:
            key = _feeling_key(item)
            if key and key not in feelings:
                feelings.append(key)

    return {
        "stage": stage,
        "valid": valid,
        "emotion": emotion,
        "label": label,
        "intensity": intensity,
        "clarity": _intensity(raw.get("clarity")),
        "overwhelm": _intensity(raw.get("overwhelm")),
        "custom_emotion": custom,
        "feelings": feelings,
        "feeling_labels": [FEELING_LABELS[key] for key in feelings],
    }


def _direction(
    state_a: Dict[str, Any], state_b: Dict[str, Any]
) -> Tuple[str, Optional[int], List[str]]:
    if not state_a.get("valid") or not state_b.get("valid"):
        return "Uncertain", None, ["Both an initial and a final state are needed."]

    start = int(state_a["intensity"])
    end = int(state_b["intensity"])
    delta = end - start
    feelings = set(state_b.get("feelings") or [])
    positive = feelings & POSITIVE_FEELINGS
    same = "same_as_before" in feelings

    reasons: List[str] = []
    if delta:
        reasons.append(f"Intensity moved from {start} to {end}.")
    else:
        reasons.append(f"Intensity stayed at {start}.")
    if positive:
        labels = ", ".join(FEELING_LABELS[key] for key in sorted(positive))
        reasons.append(f"You also marked: {labels}.")
    if same:
        reasons.append("You marked: Same as before.")

    # "Same as before" cannot become a success claim. If the intensity also
    # moved a lot, the signals conflict, so say uncertain rather than improved.
    if same and not positive:
        if delta <= -2:
            return "Uncertain", delta, reasons
        if delta <= 0:
            return "Maintained", delta, reasons

    if delta <= -2:
        return "Improved", delta, reasons
    if delta == -1:
        return ("Improved" if positive else "Maintained"), delta, reasons
    if delta == 0:
        if same and not positive:
            return "Maintained", delta, reasons
        return ("Improved" if positive else "Maintained"), delta, reasons
    if delta == 1:
        # A higher final intensity is never a success, even if one warm word
        # was also selected. With mixed signals, say so honestly.
        return ("Uncertain" if positive and not same else "Worsened"), delta, reasons
    return "Worsened", delta, reasons


def transition(
    state_a: Optional[Dict[str, Any]],
    state_b: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    start = normalise_state(state_a, stage="A")
    end = normalise_state(state_b, stage="B")
    direction, delta, reasons = _direction(start, end)
    metrics: Dict[str, Any] = {}
    for field, label in (("clarity", "Clarity"), ("overwhelm", "Overwhelm")):
        before = start.get(field)
        after = end.get(field)
        if before is not None and after is not None:
            metrics[field] = {
                "initial": before,
                "final": after,
                "delta": after - before,
                "label": label,
            }
    return {
        "direction": direction,
        "delta": delta,
        "reasons": reasons,
        "metrics": metrics,
        # Clarity and overwhelm are descriptive. They never override the
        # primary emotion/intensity comparison.
        "initial": start if start["valid"] else None,
        "final": end if end["valid"] else None,
    }


def options() -> Dict[str, Any]:
    return {
        "initial_prompt": INITIAL_PROMPT,
        "final_prompt": FINAL_PROMPT,
        "emotions": [{"value": key, "label": label} for key, label in EMOTIONS],
        "feelings": [{"value": key, "label": label} for key, label in FEELINGS],
        "intensity": {"min": 1, "max": 10},
    }
