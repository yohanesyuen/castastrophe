"""Pure narrative boundary; deliberately owns no mutable world state.

Only witnessed event text crosses this boundary. Never pass character sheets or
world objects to a narrator, director, or inference worker.
"""

import hashlib
import re
from dataclasses import dataclass


def normalized(text: str) -> str:
    return " ".join(text.casefold().split())


@dataclass(frozen=True)
class Beat:
    event_id: str
    scene: str
    actor: str
    text: str
    witnesses: frozenset[str]
    public: bool = False
    category: str = "decision"


def select_scene(
    beats: tuple[Beat, ...], scene: str, pov: str, limit: int = 32
) -> tuple[Beat, ...]:
    """Limited POV includes only witnessed events, even if publicly recorded."""
    if not 1 <= limit <= 128:
        raise ValueError("scene budget must be between 1 and 128")
    return tuple(b for b in beats if b.scene in {scene, "*"} and pov in b.witnesses)[-limit:]


def public_director_state(beats: tuple[Beat, ...], limit: int = 16) -> tuple[dict, ...]:
    if not 1 <= limit <= 32:
        raise ValueError("director budget must be between 1 and 32")
    return tuple(
        {"event_id": b.event_id, "scene": b.scene, "actor": b.actor, "text": b.text}
        for b in beats
        if b.public
    )[-limit:]


def deduplicate_paragraphs(prose: str) -> str:
    """Remove exact duplicates and immediately repeated sentence-length suffixes."""
    seen: set[str] = set()
    result = []
    for paragraph in re.split(r"\n\s*\n", prose.strip()):
        key = normalized(paragraph)
        repeated_suffix = bool(result and len(key.split()) >= 8
                               and normalized(result[-1]).endswith(key))
        if key and key not in seen and not repeated_suffix:
            seen.add(key)
            result.append(paragraph.strip())
    return "\n\n".join(result)


@dataclass(frozen=True)
class RepetitionKey:
    actor: str
    intent: str
    target: str | None
    content: str
    circumstance: str

    @classmethod
    def create(
        cls,
        actor: str,
        intent: str,
        target: str | None,
        content: str,
        circumstance: str,
    ) -> "RepetitionKey":
        # Circumstance must be a digest of relevant observed facts, not a clock.
        return cls(actor, intent, target, normalized(content), circumstance)


@dataclass(frozen=True)
class Draft:
    revision_id: str
    parent_id: str | None
    pov: str
    prose: str
    source_event_ids: tuple[str, ...]

    @classmethod
    def create(
        cls, pov: str, prose: str, beats: tuple[Beat, ...], parent_id: str | None = None
    ) -> "Draft":
        if not pov or not beats or any(pov not in b.witnesses for b in beats):
            raise ValueError("draft requires witnessed sources and a POV")
        clean = deduplicate_paragraphs(prose)
        if not clean:
            raise ValueError("empty draft")
        import json

        ids = tuple(b.event_id for b in beats)
        identity = json.dumps([parent_id, pov, clean, ids], ensure_ascii=False)
        digest = hashlib.sha256(identity.encode()).hexdigest()
        return cls(digest, parent_id, pov, clean, ids)


@dataclass(frozen=True)
class Review:
    revision_id: str
    reviewer: str
    approved: bool
    note: str


def approved_export(draft: Draft, review: Review) -> str:
    """Pure approval guard, not an authenticated review or durable history store."""
    if (
        review.revision_id != draft.revision_id
        or not review.approved
        or not review.reviewer.strip()
    ):
        raise PermissionError("this exact revision needs human approval")
    return draft.prose
