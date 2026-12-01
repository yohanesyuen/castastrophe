"""Characters remain in the world when their human controller leaves."""
from django.db import transaction
from evennia.objects.objects import DefaultCharacter, DefaultObject


def _record(actor, kind, text, witnesses=None, public=True):
    if actor.ndb.engine_action or not actor.db.world_root:
        return
    from .adapter import EvenniaWorld, object_id
    world = EvenniaWorld(actor.db.world_root)
    with transaction.atomic():
        world._event(object_id(actor), kind, text,
                     witnesses if witnesses is not None else world._witnesses(actor),
                     object_id(actor.location) if actor.location else None,
                     kind not in {"speak", "whisper", "inspect"}, public)
    service = world.root.ndb.simulation
    if service:
        service.flush_events()


class ActorCharacter(DefaultCharacter):
    def at_look(self, target, **kwargs):
        description = super().at_look(target, **kwargs)
        if target.access(self, "view"):
            from .adapter import object_id
            _record(self, "inspect", f"{self.key} looks at {target.key}: {description}",
                    [object_id(self)], False)
        return description

    def at_post_move(self, source_location, move_type="move", **kwargs):
        super().at_post_move(source_location, move_type=move_type, **kwargs)
        from .adapter import object_id
        witnesses = [object_id(obj) for room in (source_location, self.location) if room
                     for obj in room.contents if obj.db.is_actor]
        _record(self, "move", f"{self.key} moves to {self.location.key}.", sorted(set(witnesses)))

    def at_say(self, message, msg_self=None, msg_location=None, receivers=None,
               msg_receivers=None, **kwargs):
        result = super().at_say(message, msg_self=msg_self, msg_location=msg_location,
                                receivers=receivers, msg_receivers=msg_receivers, **kwargs)
        whisper = bool(kwargs.get("whisper"))
        witnesses = None
        if whisper:
            from evennia.utils.utils import make_iter

            from .adapter import object_id
            witnesses = sorted({object_id(self), *(object_id(obj) for obj in make_iter(receivers))})
        _record(self, "whisper" if whisper else "speak", f"{self.key}: {message}", witnesses, not whisper)
        return result

    def at_post_puppet(self, **kwargs):
        self.db.human_controlled = True
        self.db.control_generation = int(self.db.control_generation or 0) + 1
        super().at_post_puppet(**kwargs)

    def at_post_unpuppet(self, account=None, session=None, **kwargs):
        # DefaultCharacter removes logged-out characters; agent lives continue.
        if not self.sessions.count():
            self.db.human_controlled = False
            self.db.control_generation = int(self.db.control_generation or 0) + 1


class WorldObject(DefaultObject):
    def at_get(self, getter, **kwargs):
        super().at_get(getter, **kwargs)
        _record(getter, "take", f"{getter.key} takes {self.key}.")

    def at_drop(self, dropper, **kwargs):
        super().at_drop(dropper, **kwargs)
        _record(dropper, "drop", f"{dropper.key} drops {self.key}.")

    def at_give(self, giver, getter, **kwargs):
        super().at_give(giver, getter, **kwargs)
        _record(giver, "give", f"{giver.key} gives {self.key} to {getter.key}.")
