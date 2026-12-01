"""Append-only story metadata. Mutable spatial state belongs to Evennia."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import asdict
from pathlib import Path

from novel.narrative import Draft


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


class Store:
    def __init__(self, path: str | Path):
        path = Path(path)
        if path.name in {"world.sqlite3", "world_spatial.sqlite3"}:
            raise ValueError("legacy world databases are read-only migration sources")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        tables = {
            row[0]
            for row in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        allowed = {
            "story_events",
            "story_identities",
            "story_memories",
            "story_objectives",
            "story_drafts",
            "story_reviews",
            "story_attempts",
            "story_scene_metadata",
            "sqlite_sequence",
        }
        if tables - allowed:
            self.db.close()
            raise ValueError(
                "database contains non-story state; choose a separate metadata path"
            )
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS story_events (seq INTEGER PRIMARY KEY,
                id TEXT UNIQUE NOT NULL, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS story_identities (actor TEXT PRIMARY KEY,
                data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS story_memories (actor TEXT PRIMARY KEY,
                data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS story_objectives (actor TEXT PRIMARY KEY,
                data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS story_drafts (seq INTEGER PRIMARY KEY,
                scene TEXT NOT NULL, revision TEXT UNIQUE NOT NULL, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS story_reviews (seq INTEGER PRIMARY KEY,
                scene TEXT NOT NULL, revision TEXT NOT NULL REFERENCES story_drafts(revision),
                data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS story_scene_metadata (seq INTEGER PRIMARY KEY,
                scene TEXT NOT NULL, revision TEXT UNIQUE NOT NULL REFERENCES story_drafts(revision),
                data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS story_attempts (seq INTEGER PRIMARY KEY,
                actor TEXT NOT NULL, data TEXT NOT NULL);
        """)
        for table in (
            "story_events",
            "story_drafts",
            "story_reviews",
            "story_identities",
            "story_attempts",
            "story_scene_metadata",
        ):
            for operation in ("UPDATE", "DELETE"):
                self.db.execute(
                    f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{operation} "
                    f"BEFORE {operation} ON {table} BEGIN "
                    "SELECT RAISE(ABORT,'append-only history'); END"
                )
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def append_event(self, event: dict) -> str:
        item = dict(event)
        if item.get("id") and item.get("event_id") and item["id"] != item["event_id"]:
            raise ValueError("conflicting event IDs")
        event_id = str(item.get("event_id") or item.get("id") or uuid.uuid4())
        item["id"] = event_id
        item["event_id"] = event_id
        required = {
            "actor",
            "kind",
            "text",
            "witnesses",
            "public",
            "consequential",
            "world_revision",
            "location",
        }
        if not required <= item.keys() or not isinstance(item["witnesses"], list):
            raise ValueError("incomplete event envelope")
        encoded = _json(item)
        old = self.db.execute(
            "SELECT data FROM story_events WHERE id=?", (event_id,)
        ).fetchone()
        if old:
            if old[0] != encoded:
                raise ValueError("event identity collision")
            return event_id
        with self.db:
            self.db.execute(
                "INSERT INTO story_events(id,data) VALUES (?,?)", (event_id, encoded)
            )
        return event_id

    def events(
        self,
        actor: str | None = None,
        public_only: bool = False,
        limit: int | None = None,
    ) -> list[dict]:
        values = [
            json.loads(row[0])
            for row in self.db.execute("SELECT data FROM story_events ORDER BY seq")
        ]
        if actor is not None:
            values = [
                e for e in values if e["actor"] == actor or actor in e["witnesses"]
            ]
        if public_only:
            values = [e for e in values if e["public"]]
        if limit is not None:
            if limit < 1:
                raise ValueError("limit must be positive")
            values = values[-limit:]
        return values

    def _get(self, table: str, actor: str, default: object) -> object:
        row = self.db.execute(
            f"SELECT data FROM {table} WHERE actor=?", (actor,)
        ).fetchone()
        return json.loads(row[0]) if row else default

    def identity(self, actor: str) -> dict | None:
        return self._get("story_identities", actor, None)

    def save_identity(self, actor: str, sheet: dict) -> None:
        old = self.identity(actor)
        if old is not None:
            if old != sheet:
                raise ValueError("identity already established")
            return
        with self.db:
            self.db.execute(
                "INSERT INTO story_identities VALUES (?,?)", (actor, _json(sheet))
            )

    def memory(self, actor: str) -> dict:
        return self._get(
            "story_memories", actor, {"summary": "", "through_event": None}
        )

    def save_memory(self, actor: str, summary: str, through_event: str) -> None:
        if through_event not in {e["id"] for e in self.events(actor)}:
            raise ValueError("memory cutoff must be a witnessed event")
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO story_memories VALUES (?,?)",
                (actor, _json({"summary": summary, "through_event": through_event})),
            )

    def objectives(self, actor: str) -> list:
        return self._get("story_objectives", actor, [])

    def save_objectives(self, actor: str, objectives: list) -> None:
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO story_objectives VALUES (?,?)",
                (actor, _json(objectives)),
            )

    def record_attempt(
        self, actor: str, proposal: dict, circumstance: str, redundant: bool
    ) -> None:
        record = {
            "actor": actor,
            "proposal": proposal,
            "circumstance": circumstance,
            "redundant": redundant,
        }
        with self.db:
            self.db.execute(
                "INSERT INTO story_attempts(actor,data) VALUES (?,?)",
                (actor, _json(record)),
            )

    def attempts(self, actor: str, limit: int = 24) -> list[dict]:
        if limit < 1:
            raise ValueError("limit must be positive")
        rows = self.db.execute(
            "SELECT data FROM story_attempts WHERE actor=? ORDER BY seq DESC LIMIT ?",
            (actor, limit),
        )
        return list(reversed([json.loads(row[0]) for row in rows]))

    def save_draft(self, scene: str, draft: Draft) -> None:
        event_ids = {e["id"] for e in self.events(draft.pov)}
        if not set(draft.source_event_ids) <= event_ids:
            raise ValueError("draft sources must be witnessed stored events")
        previous = self.drafts(scene)
        if any(d.revision_id == draft.revision_id for d in previous):
            return
        if draft.parent_id != (previous[-1].revision_id if previous else None):
            raise ValueError("revision parent must be latest scene draft")
        with self.db:
            self.db.execute(
                "INSERT INTO story_drafts(scene,revision,data) VALUES (?,?,?)",
                (scene, draft.revision_id, _json(asdict(draft))),
            )

    def drafts(self, scene: str) -> list[Draft]:
        result = []
        for row in self.db.execute(
            "SELECT data FROM story_drafts WHERE scene=? ORDER BY seq", (scene,)
        ):
            value = json.loads(row[0])
            value["source_event_ids"] = tuple(value["source_event_ids"])
            result.append(Draft(**value))
        return result

    def save_scene_metadata(
        self, scene: str, revision_id: str, metadata: dict[str, object]
    ) -> None:
        drafts = {d.revision_id: d for d in self.drafts(scene)}
        if revision_id not in drafts:
            raise ValueError("unknown scene revision")
        required = {"critique", "notes", "perspective", "issues", "source_event_ids"}
        if not required <= metadata.keys():
            raise ValueError(
                "scene metadata requires critique, notes, perspective, issues and source links"
            )
        if any(
            not isinstance(metadata[key], str)
            for key in ("critique", "notes", "perspective")
        ):
            raise TypeError("scene critique, notes and perspective must be text")
        if metadata["perspective"] not in {
            "limited-third",
            "first-person",
            "objective",
        }:
            raise ValueError("unsupported narrative perspective")
        for key in ("issues", "source_event_ids"):
            if not isinstance(metadata[key], list) or any(
                not isinstance(value, str) for value in metadata[key]
            ):
                raise TypeError("scene issues and source links must be text lists")
        if tuple(metadata["source_event_ids"]) != drafts[revision_id].source_event_ids:
            raise ValueError("metadata sources must match exact draft revision")
        encoded = _json(metadata)
        existing = self.db.execute(
            "SELECT scene,data FROM story_scene_metadata WHERE revision=?",
            (revision_id,),
        ).fetchone()
        if existing:
            if existing["scene"] != scene or existing["data"] != encoded:
                raise ValueError("scene metadata is immutable")
            return
        with self.db:
            self.db.execute(
                "INSERT INTO story_scene_metadata(scene,revision,data) VALUES (?,?,?)",
                (scene, revision_id, encoded),
            )

    def scene_metadata(self, scene: str) -> list[dict[str, object]]:
        return [
            {**json.loads(row["data"]), "revision_id": row["revision"]}
            for row in self.db.execute(
                "SELECT revision,data FROM story_scene_metadata WHERE scene=? ORDER BY seq",
                (scene,),
            )
        ]

    def reviews(self, scene: str) -> list[dict]:
        return [
            json.loads(row[0])
            for row in self.db.execute(
                "SELECT data FROM story_reviews WHERE scene=? ORDER BY seq", (scene,)
            )
        ]

    def review(
        self, scene: str, revision_id: str, decision: str, reviewer: str, note: str = ""
    ) -> None:
        if decision not in {"approve", "reject", "revise"} or not reviewer.strip():
            raise ValueError("human reviewer and valid decision required")
        if revision_id not in {d.revision_id for d in self.drafts(scene)}:
            raise ValueError("unknown scene revision")
        if decision == "approve" and any(
            m["revision_id"] == revision_id and m["issues"]
            for m in self.scene_metadata(scene)
        ):
            raise PermissionError("revision has unresolved editorial checks")
        record = {
            "revision_id": revision_id,
            "decision": decision,
            "reviewer": reviewer,
            "note": note,
        }
        with self.db:
            self.db.execute(
                "INSERT INTO story_reviews(scene,revision,data) VALUES (?,?,?)",
                (scene, revision_id, _json(record)),
            )

    def approved(self, scene: str) -> Draft:
        from novel.engine.narrator import prose_issues

        drafts = self.drafts(scene)
        if not drafts:
            raise PermissionError("no draft")
        draft = drafts[-1]
        reviews = [
            r for r in self.reviews(scene) if r["revision_id"] == draft.revision_id
        ]
        if not reviews or reviews[-1]["decision"] != "approve":
            raise PermissionError("latest scene revision needs human approval")
        if any(
            m["revision_id"] == draft.revision_id and m["issues"]
            for m in self.scene_metadata(scene)
        ):
            raise PermissionError("scene has unresolved editorial checks")
        if prose_issues(draft.prose):
            raise PermissionError("scene has unresolved automated prose checks")
        return draft
