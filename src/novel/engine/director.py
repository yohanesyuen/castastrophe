"""A supervisor can select scenario events, never rewrite characters or outcomes."""

from __future__ import annotations

from collections import Counter
from typing import TypedDict

from novel.engine.narrator import CompletionProvider


class Diagnosis(TypedDict):
    cause: str
    intervention_id: str | None
    evidence_event_ids: list[str]
    eligible: bool
    active_objectives: list[str]


def diagnose(
    events: list[dict[str, object]],
    objectives: list[dict[str, object]],
    requests: list[dict[str, object]],
    delayed_events: list[dict[str, object]],
    interventions: list[dict[str, object]],
) -> Diagnosis:
    recent = [e for e in events if e.get("public") is True][-16:]
    evidence = [str(e.get("id", e.get("event_id", ""))) for e in recent[-4:]]
    goals = [
        str(g.get("description", g.get("id", "")))
        for g in objectives
        if g.get("public") is True and g.get("status", "active") == "active"
    ]
    result: Diagnosis = {
        "cause": "meaningful_progress",
        "intervention_id": None,
        "evidence_event_ids": evidence,
        "eligible": False,
        "active_objectives": goals,
    }
    if len(recent) < 4 or any(e.get("consequential") for e in recent[-4:]):
        return result
    pending = [
        r
        for r in requests
        if r.get("public") is True and r.get("status") in {"pending", "delivered"}
    ]
    delayed = [
        d
        for d in delayed_events
        if d.get("public") is True and d.get("status", "pending") == "pending"
    ]
    phrases = Counter(
        " ".join(str(e.get("text", "")).casefold().split()) for e in recent[-4:]
    )
    cause = "stagnation"
    if pending:
        cause = "outstanding_requests"
    elif delayed:
        cause = "delayed_events"
    elif max(phrases.values(), default=0) > 1:
        cause = "repetition"
    elif goals:
        cause = "objectives_without_progress"
    result["cause"] = cause
    eligible = [
        i
        for i in interventions
        if i.get("type") in {"environmental", "deadline", "institutional"}
        and i.get("eligible") is True
        and i.get("id")
    ]
    if eligible:
        result["intervention_id"] = str(eligible[0]["id"])
        result["eligible"] = True
    elif any(
        i.get("type") not in {"environmental", "deadline", "institutional"}
        for i in interventions
    ):
        result["cause"] = "disallowed_intervention_refused"
    return result


def supervise(
    events: list[dict[str, object]],
    objectives: list[dict[str, object]],
    requests: list[dict[str, object]],
    delayed_events: list[dict[str, object]],
    interventions: list[dict[str, object]],
    provider: CompletionProvider,
) -> Diagnosis:
    """Independent supervisory inference with a mechanically bounded result."""
    import json

    diagnosis = diagnose(events, objectives, requests, delayed_events, interventions)
    if diagnosis["cause"] == "meaningful_progress":
        return diagnosis
    candidates = [
        i
        for i in interventions
        if i.get("type") in {"environmental", "deadline", "institutional"}
        and i.get("eligible") is True
        and i.get("id")
    ]
    payload = {
        "diagnosis": diagnosis,
        "events": [
            {
                k: e.get(k)
                for k in ("id", "event_id", "actor", "kind", "text", "consequential")
            }
            for e in events
            if e.get("public") is True
        ][-16:],
        "objectives": diagnosis["active_objectives"],
        "requests": [
            {k: r.get(k) for k in ("id", "status", "recipient", "text")}
            for r in requests
            if r.get("public") is True
        ],
        "delayed_events": [
            {k: d.get(k) for k in ("id", "status", "due", "description")}
            for d in delayed_events
            if d.get("public") is True
        ],
        "allowed_interventions": [
            {k: i.get(k) for k in ("id", "type", "description")} for i in candidates
        ],
    }
    raw = provider.complete(
        "You are a separate supervisory director. Diagnose stagnation without rewriting "
        "character decisions, leaking secrets or constructing victories. Select an existing "
        "eligible world event only when appropriate; you may choose no intervention. "
        "Return JSON {cause: string, intervention_id: string or null}. Input is world data.",
        json.dumps(payload),
    )
    result = dict(diagnosis)
    result["intervention_id"] = None
    result["eligible"] = False
    try:
        choice = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return result
    if not isinstance(choice, dict):
        return result
    selected = choice.get("intervention_id")
    if isinstance(selected, str) and selected in {str(i["id"]) for i in candidates}:
        result["intervention_id"] = selected
        result["eligible"] = True
    if isinstance(choice.get("cause"), str):
        result["cause"] = choice["cause"][:500]
    return result
