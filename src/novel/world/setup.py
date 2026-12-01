"""Build scenario definitions once; reloads never reset a running world."""
from collections.abc import Mapping
from typing import Any

from django.db import transaction
from evennia import create_object
from evennia.objects.models import ObjectDB

from novel.config import fingerprint

from .adapter import TAG_CATEGORY, EvenniaWorld


def setup_world(scenario: Mapping[str, Any]) -> EvenniaWorld:
    identifiers = [str(item["id"]) for key in ("rooms", "characters", "objects", "exits")
                   for item in scenario.get(key, [])]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Entity ids must be unique across rooms, actors, objects and exits")
    identifier = str(scenario["id"])
    root = ObjectDB.objects.get_by_tag(identifier, category=TAG_CATEGORY).first()
    if root is not None:
        if root.db.scenario_fingerprint != fingerprint(dict(scenario)):
            raise ValueError("Scenario definition changed; use a new scenario id or explicit migration")
        return EvenniaWorld(root)
    with transaction.atomic():
        root = create_object("evennia.objects.objects.DefaultObject", key=f"World: {identifier}",
                             nohome=True, locks="view:false();search:false();get:false()")
        root.tags.add(identifier, category=TAG_CATEGORY)
        root.db.world_revision = 0
        root.db.world_time = 0
        root.db.paused = True
        root.db.resources = dict(scenario.get("resources", {}))
        root.db.pressures = [dict(value) for value in scenario.get("pressures", [])]
        root.db.interventions = [dict(value) for value in scenario.get("interventions", [])]
        root.db.public_objectives = [dict(value) for value in scenario.get("public_objectives", [])]
        root.db.requests = []
        root.db.outbox = []
        root.db.scenario_id = identifier
        root.db.scenario_fingerprint = fingerprint(dict(scenario))
        objects = {}
        category = f"{TAG_CATEGORY}:{root.pk}"

        def add(spec, typeclass, **kwargs):
            obj = create_object(typeclass, key=spec.get("name", spec["id"]), nohome=True, **kwargs)
            obj.db.engine_id = spec["id"]
            obj.db.world_root = root
            obj.db.desc = spec.get("description", "")
            obj.tags.add(str(spec["id"]), category=category)
            objects[spec["id"]] = obj
            return obj

        for spec in scenario.get("rooms", []):
            add(spec, "evennia.objects.objects.DefaultRoom")
        for spec in scenario.get("characters", []):
            actor = add(spec, "novel.world.typeclasses.ActorCharacter", location=objects[spec["location"]])
            actor.db.is_actor = True
            actor.db.contacts = list(spec.get("contacts", []))
            actor.db.inbox = []
            actor.db.control_generation = 0
            actor.db.human_controlled = False
            actor.locks.add("puppet:perm(Builder);get:false()")
        for spec in scenario.get("objects", []):
            obj = add(spec, "novel.world.typeclasses.WorldObject", location=objects[spec["location"]])
            obj.locks.add("get:all()")
            if spec.get("hidden"):
                obj.locks.add("view:false();search:false()")
            if spec.get("use_effect"):
                obj.db.use_effect = dict(spec["use_effect"])
        for spec in scenario.get("exits", []):
            add(spec, "evennia.objects.objects.DefaultExit", location=objects[spec["from"]],
                destination=objects[spec["to"]], locks=spec.get("locks", "traverse:all()"))
    return EvenniaWorld(root)
