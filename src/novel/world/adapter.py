"""Reactor-thread adapter; Evennia owns every mutable world fact."""
from collections.abc import Callable, Mapping
from typing import Any
from uuid import uuid4

from django.db import transaction
from evennia.objects.models import ObjectDB
from evennia.utils.dbserialize import deserialize

TAG_CATEGORY = "fiction-engine"
KINDS = frozenset({"move", "inspect", "take", "drop", "give", "speak", "whisper",
                   "request", "reply", "conceal", "refuse", "wait", "use", "think", "share"})


def object_id(obj) -> str:
    return str(obj.db.engine_id or obj.dbref)


class EvenniaWorld:
    def __init__(self, root, event_sink: Callable[[dict], None] | None = None):
        self.root = root
        self.event_sink = event_sink

    def _category(self) -> str:
        return f"{TAG_CATEGORY}:{self.root.pk}"

    def _find(self, identifier: str):
        return ObjectDB.objects.get_by_tag(str(identifier), category=self._category()).first()

    def _actor(self, actor_id: str):
        actor = self._find(actor_id)
        if actor is None or not actor.db.is_actor:
            raise ValueError(f"Unknown actor: {actor_id}")
        return actor

    def actor_ids(self) -> list[str]:
        return sorted(object_id(obj) for obj in ObjectDB.objects.get_by_tag(
            category=self._category()) if obj.db.is_actor)

    @property
    def revision(self) -> int:
        return int(self.root.db.world_revision or 0)

    @property
    def time(self) -> int:
        return int(self.root.db.world_time or 0)

    @property
    def paused(self) -> bool:
        return bool(self.root.db.paused)

    @paused.setter
    def paused(self, value: bool) -> None:
        self.root.db.paused = bool(value)

    def generation(self, actor_id: str) -> int:
        return int(self._actor(actor_id).db.control_generation or 0)

    def is_human(self, actor_id: str) -> bool:
        actor = self._actor(actor_id)
        return bool(actor.db.human_controlled or actor.sessions.count())

    def control(self, actor_id: str, human: bool) -> int:
        actor = self._actor(actor_id)
        actor.db.human_controlled = bool(human)
        actor.db.control_generation = self.generation(actor_id) + 1
        return self.generation(actor_id)

    def _visible(self, actor, obj) -> bool:
        return bool(obj.access(actor, "view", default=True)
                    and obj.access(actor, "search", default=True))

    def observe(self, actor_id: str) -> dict:
        actor = self._actor(actor_id)
        room = actor.location
        visible = [obj for obj in room.contents if obj != actor and self._visible(actor, obj)] if room else []
        return deserialize({"actor": actor_id, "location": object_id(room) if room else None,
                "description": str(room.db.desc or "") if room and self._visible(actor, room) else "",
                "entities": [{"id": object_id(obj), "name": obj.get_display_name(actor),
                              "description": str(obj.db.desc or "")} for obj in visible if not obj.destination],
                "exits": [{"id": object_id(obj), "name": obj.get_display_name(actor),
                           "traversable": bool(obj.access(actor, "traverse"))}
                          for obj in visible if obj.destination],
                "inventory": [{"id": object_id(obj), "name": obj.get_display_name(actor)}
                              for obj in actor.contents if self._visible(actor, obj)],
                "inbox": [dict(message) for message in (actor.db.inbox or [])],
                "resources": dict(self.root.db.resources or {}),
                "world_time": self.time, "world_revision": self.revision,
                "control_generation": self.generation(actor_id)})

    def _witnesses(self, actor) -> list[str]:
        if not actor.location:
            return [object_id(actor)]
        return sorted(object_id(obj) for obj in actor.location.contents if obj.db.is_actor)

    def _event(self, actor: str, kind: str, text: str, witnesses: list[str],
               location: str | None, consequential: bool, public: bool = True) -> dict:
        self.root.db.world_revision = self.revision + 1
        event = {"event_id": uuid4().hex, "actor": actor, "kind": kind,
                 "text": text, "witnesses": witnesses, "public": public,
                 "consequential": consequential, "world_revision": self.revision,
                 "location": location, "world_time": self.time}
        self.root.db.outbox = [*(self.root.db.outbox or []), event]
        return event

    def _deliver_sink(self, event: dict) -> None:
        if self.event_sink is not None:
            self.event_sink(event)
            self.acknowledge(event["event_id"])

    def pending_events(self) -> list[dict]:
        return deserialize(self.root.db.outbox or [])

    def acknowledge(self, event_id: str) -> None:
        self.root.db.outbox = [dict(event) for event in self.root.db.outbox or []
                               if event["event_id"] != event_id]

    def execute(self, actor_id: str, proposal: Mapping[str, Any],
                expected_generation: int | None = None) -> dict:
        actor = self._actor(actor_id)
        if expected_generation is not None and expected_generation != self.generation(actor_id):
            return {"accepted": False, "reason": "Control changed while deciding"}
        if self.is_human(actor_id) and not proposal.get("human", False):
            return {"accepted": False, "reason": "Character is under human control"}
        kind = str(proposal.get("kind", ""))
        kind = {"investigate": "inspect", "respond": "reply"}.get(kind, kind)
        if kind not in KINDS:
            return {"accepted": False, "reason": "Unsupported action"}
        actor.ndb.engine_action = True
        try:
            with transaction.atomic():
                result = self._execute(actor, kind, proposal)
        finally:
            actor.ndb.engine_action = False
        if result.get("event"):
            self._deliver_sink(result["event"])
        return result

    def _execute(self, actor, kind: str, proposal: Mapping[str, Any]) -> dict:
        actor_id = object_id(actor)
        identifier = proposal.get("object_id") or proposal.get("target")
        target = self._find(str(identifier)) if identifier else None
        content = str(proposal.get("content") or "")[:4000]
        room = actor.location
        witnesses = self._witnesses(actor)
        location = object_id(room) if room else None
        public = kind not in {"whisper", "request", "reply", "conceal"}
        consequential = kind not in {"speak", "whisper", "refuse", "wait"}
        if kind in {"speak", "whisper", "request", "reply", "refuse"}:
            return self._communication(actor, kind, target, content, proposal)
        if kind == "think":
            text, witnesses, public, consequential = content, [actor_id], False, False
        elif kind == "wait":
            text = f"{actor.key} waits."
        elif target is None:
            return {"accepted": False, "reason": "Target does not exist"}
        elif not self._visible(actor, target):
            return {"accepted": False, "reason": "Target is not observable"}
        elif kind == "move":
            if target.location != room or not target.destination or not target.access(actor, "traverse"):
                return {"accepted": False, "reason": "Exit is unavailable"}
            target.at_traverse(actor, target.destination)
            if actor.location != target.destination:
                return {"accepted": False, "reason": "Movement failed"}
            witnesses = sorted(set(witnesses + self._witnesses(actor)))
            text = f"{actor.key} moves through {target.key}."
        elif kind == "inspect":
            if target.location not in (room, actor) and target != room:
                return {"accepted": False, "reason": "Target is out of reach"}
            text = f"{actor.key} examines {target.key}: {target.db.desc or 'Nothing further is apparent.'}"
            inspected = list(actor.db.inspected or [])
            consequential = object_id(target) not in inspected
            actor.db.inspected = sorted(set(inspected + [object_id(target)]))
            witnesses, public = [actor_id], False
        elif kind == "share":
            if object_id(target) not in (actor.db.inspected or []):
                return {"accepted": False, "reason": "Inspect evidence before sharing it"}
            text = f"{actor.key} shares what they found about {target.key}: {target.db.desc or ''}"
        elif kind == "take":
            if target.location != room or target.db.is_actor or target.destination:
                return {"accepted": False, "reason": "Object is no longer available"}
            if not target.access(actor, "get") or not target.at_pre_get(actor):
                return {"accepted": False, "reason": "Object cannot be taken"}
            if not target.move_to(actor, quiet=True, move_type="get"):
                return {"accepted": False, "reason": "Object could not be moved"}
            target.at_get(actor)
            text = f"{actor.key} takes {target.key}."
        elif kind == "drop":
            if target.location != actor or not room or not target.at_pre_drop(actor):
                return {"accepted": False, "reason": "Object cannot be dropped"}
            if not target.move_to(room, quiet=True, move_type="drop"):
                return {"accepted": False, "reason": "Object could not be dropped"}
            target.at_drop(actor)
            text = f"{actor.key} drops {target.key}."
        elif kind == "give":
            recipient = self._find(str(proposal.get("target") or ""))
            if target.location != actor or recipient is None or recipient.location != room:
                return {"accepted": False, "reason": "Recipient or carried object unavailable"}
            if not target.at_pre_give(actor, recipient) or not target.move_to(recipient, quiet=True, move_type="give"):
                return {"accepted": False, "reason": "Object could not be given"}
            target.at_give(actor, recipient)
            text = f"{actor.key} gives {target.key} to {recipient.key}."
        elif kind == "conceal":
            if target.location != actor:
                return {"accepted": False, "reason": "Only carried objects can be concealed"}
            target.locks.add(f"view:id({actor.pk});search:id({actor.pk})")
            witnesses = [actor_id]
            text = f"{actor.key} conceals {target.key}."
        elif kind == "use":
            if target.location not in (room, actor):
                return {"accepted": False, "reason": "Object is out of reach"}
            effect = target.db.use_effect
            if not isinstance(effect, Mapping) or target.db.used:
                return {"accepted": False, "reason": "No available interaction"}
            if not target.access(actor, "use", default=True):
                return {"accepted": False, "reason": "Interaction denied"}
            resources = dict(self.root.db.resources or {})
            resource = str(effect["resource"])
            amount = int(effect["amount"])
            resources[resource] = resources.get(resource, 0) + amount
            if resources[resource] < 0:
                return {"accepted": False, "reason": "Insufficient resource"}
            self.root.db.resources = resources
            target.db.used = True
            text = str(effect.get("description") or f"{actor.key} uses {target.key}.")
        else:
            return {"accepted": False, "reason": "Unsupported action"}
        event = self._event(actor_id, kind, text, witnesses, location, consequential, public)
        return {"accepted": True, "reason": "", "event": event}

    def _communication(self, actor, kind, target, content, proposal) -> dict:
        if not content:
            return {"accepted": False, "reason": "Communication requires content"}
        witnesses = self._witnesses(actor)
        public = kind in {"speak", "refuse"}
        if not public:
            if target is None or not target.db.is_actor:
                return {"accepted": False, "reason": "A character recipient is required"}
            if kind == "whisper" and target.location != actor.location:
                return {"accepted": False, "reason": "Recipient is too far away"}
            if kind in {"request", "reply"} and target.location != actor.location and object_id(target) not in (actor.db.contacts or []):
                return {"accepted": False, "reason": "No communication channel to recipient"}
            witnesses = sorted({object_id(actor), object_id(target)})
        text = f"{actor.key}: {content}"
        event = self._event(object_id(actor), kind, text, witnesses,
                            object_id(actor.location) if actor.location else None,
                            kind in {"request", "reply"}, public)
        if kind in {"request", "reply"}:
            message = {"id": event["event_id"], "sender": object_id(actor),
                       "recipient": object_id(target), "content": content,
                       "status": "delivered", "kind": kind,
                       "in_reply_to": proposal.get("request_id")}
            target.db.inbox = [*(target.db.inbox or []), message]
            requests = [dict(item) for item in self.root.db.requests or []]
            if kind == "request":
                requests.append(message)
            else:
                request = next((item for item in requests if item["id"] == proposal.get("request_id")), None)
                if request and request["recipient"] == object_id(actor) and request["sender"] == object_id(target):
                    request["status"] = "answered"
                    request["response_event_id"] = event["event_id"]
            self.root.db.requests = requests
        for identifier in witnesses:
            recipient = self._find(identifier)
            if recipient:
                recipient.msg(text, from_obj=actor)
        return {"accepted": True, "reason": "", "event": event}

    def advance(self, seconds: int = 60) -> list[dict]:
        if seconds < 0:
            raise ValueError("World time cannot move backwards")
        events = []
        with transaction.atomic():
            self.root.db.world_time = self.time + seconds
            pressures = [dict(item) for item in self.root.db.pressures or []]
            resources = dict(self.root.db.resources or {})
            for pressure in pressures:
                if pressure.get("fired") or int(pressure["at"]) > self.time:
                    continue
                pressure["fired"] = True
                if pressure.get("resource"):
                    key = str(pressure["resource"])
                    resources[key] = max(0, resources.get(key, 0) + int(pressure.get("amount", 0)))
                events.append(self._event("environment", "pressure", str(pressure["description"]),
                                          self.actor_ids(), None, True))
            self.root.db.pressures = pressures
            self.root.db.resources = resources
        for event in events:
            self._deliver_sink(event)
        return events

    def public_state(self) -> dict:
        return deserialize({"world_time": self.time, "world_revision": self.revision,
                "resources": dict(self.root.db.resources or {}),
                "requests": [{key: item.get(key) for key in ("id", "sender", "recipient", "status", "public")}
                             for item in self.root.db.requests or [] if item.get("public")],
                "outstanding_request_count": sum(item["status"] != "answered" for item in self.root.db.requests or []),
                "objectives": [dict(item) for item in self.root.db.public_objectives or [] if item.get("public")],
                "interventions": [dict(item) for item in self.root.db.interventions or [] if item.get("eligible") and not item.get("fired")],
                "delayed_events": [{"public": True, "id": item["id"], "at": item["at"]}
                                   for item in self.root.db.pressures or [] if not item.get("fired")]})

    def intervene(self, identifier: str) -> dict:
        """Apply an existing allowlisted pressure, never a generated world edit."""
        interventions = [dict(item) for item in self.root.db.interventions or []]
        selected = next((item for item in interventions if item["id"] == identifier), None)
        if not selected or not selected.get("eligible") or selected.get("fired"):
            return {"accepted": False, "reason": "Intervention is unavailable"}
        if selected.get("type") not in {"environmental", "deadline", "institutional"}:
            return {"accepted": False, "reason": "Intervention type is forbidden"}
        with transaction.atomic():
            selected["fired"] = True
            self.root.db.interventions = interventions
            event = self._event("director", "intervention", str(selected["description"]),
                                self.actor_ids(), None, True)
        self._deliver_sink(event)
        return {"accepted": True, "reason": "", "event": event}
