"""Transparent narrative diagnostics; these do not measure artistic merit."""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from difflib import SequenceMatcher

from novel.engine.narrator import CompletionProvider
from novel.narrative import normalized


def evaluate_prose(prose: str) -> dict[str, object]:
    paragraphs = [normalized(p) for p in re.split(r"\n\s*\n", prose) if p.strip()]
    dialogue = re.findall(r'[“"]([^”"\n]+)[”"]', prose)
    similar = sum(
        SequenceMatcher(None, normalized(a), normalized(b)).ratio() >= 0.82
        for i, a in enumerate(dialogue)
        for b in dialogue[i + 1 :]
    )
    return {
        "words": len(prose.split()),
        "paragraphs": len(paragraphs),
        "exact_duplicate_paragraphs": sum(n - 1 for n in Counter(paragraphs).values()),
        "similar_dialogue_pairs": similar,
        "dialogue_pairs": len(dialogue) * (len(dialogue) - 1) // 2,
        "simulation_terms": len(
            re.findall(
                r"\b(?:ticks?|simulation|token budget|world_revision)\b",
                prose,
                re.IGNORECASE,
            )
        ),
        "iso_timestamps": len(re.findall(r"\d{4}-\d\d-\d\dT\d\d:\d\d", prose)),
        "procedural_terms": len(
            re.findall(
                r"\b(?:audit|freeze|records?|logs?|escalat\w*|discrepanc\w*)\b",
                prose,
                re.IGNORECASE,
            )
        ),
        "interpretation": "Heuristic diagnostics only; literary quality and continuity require human reading.",
    }


def event_progression(events: list[dict[str, object]]) -> dict[str, object]:
    consequential = sum(bool(e.get("consequential")) for e in events)
    return {
        "events": len(events),
        "consequential": consequential,
        "consequential_ratio": consequential / len(events) if events else 0.0,
        "actor_decisions": dict(
            Counter(str(e.get("actor")) for e in events if e.get("consequential"))
        ),
    }


def blinded_attribution(
    samples: list[dict[str, str]], judge: CompletionProvider, seed: int = 0,
    profiles: dict[str, str] | None = None
) -> dict[str, object]:
    """Judge sees shuffled unlabeled dialogue and candidate names, never the answer key."""
    if not samples or any(not s.get("actor") or not s.get("text") for s in samples):
        raise ValueError("attribution needs actor/text samples")
    names = sorted({s["actor"] for s in samples})
    if len(names) < 2:
        raise ValueError("at least two candidate speakers required")
    order = list(range(len(samples)))
    random.Random(seed).shuffle(order)
    payload = {
        "candidates": names,
        "samples": [
            {"id": str(i), "dialogue": samples[source]["text"]}
            for i, source in enumerate(order)
        ],
    }
    if profiles is not None:
        if set(profiles) != set(names):
            raise ValueError("public reference profiles must cover candidate speakers")
        payload["public_voice_and_behaviour_profiles"] = profiles
    raw = judge.complete(
        "Infer each speaker from voice and behaviour only. Speaker labels have been removed. "
        "Use supplied public voice/behaviour profiles when available. "
        "Choose a candidate or unknown. Return a JSON object mapping sample IDs to names. "
        "Do not invent a rationale when evidence is insufficient.",
        json.dumps(payload),
    )
    try:
        predictions = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("attribution judge did not return JSON") from exc
    if not isinstance(predictions, dict):
        raise TypeError("attribution result must be an object")
    correct = sum(
        predictions.get(str(i)) == samples[source]["actor"]
        for i, source in enumerate(order)
    )
    return {
        "samples": len(samples),
        "correct": correct,
        "accuracy": correct / len(samples),
        "chance_baseline": 1 / len(names),
        "predictions": predictions,
        "human_approved": False,
        "limitation": "Blinded machine attribution is diagnostic, not human editorial approval.",
    }
