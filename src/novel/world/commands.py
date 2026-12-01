"""Human interventions share the simulation's canonical action executor."""
import json

from evennia.commands.command import Command
from evennia.commands.default.cmdset_account import (
    AccountCmdSet as DefaultAccountCmdSet,
)
from evennia.commands.default.cmdset_character import (
    CharacterCmdSet as DefaultCharacterCmdSet,
)
from evennia.objects.models import ObjectDB

from .adapter import TAG_CATEGORY, EvenniaWorld, object_id


def _world(caller) -> EvenniaWorld | None:
    root = caller.db.world_root
    if root is None:
        roots = ObjectDB.objects.get_by_tag(category=TAG_CATEGORY)
        root = roots.first()
    return EvenniaWorld(root) if root else None


class CmdSimulation(Command):
    """sim status|pause|resume|step|takeover <id>|release

    World controls require Builder privileges. Takeover additionally requires
    the character's puppet lock. Releasing returns to Evennia account mode.
    """
    key = "sim"
    locks = "cmd:perm(Builder)"

    def func(self):
        world = _world(self.caller)
        if world is None:
            self.caller.msg("No simulation world exists.")
            return
        operation, _, argument = self.args.strip().partition(" ")
        service = world.root.ndb.simulation
        if operation in {"pause", "resume"}:
            world.paused = operation == "pause"
            self.caller.msg(f"Simulation {operation}d.")
        elif operation == "step":
            if service is None:
                self.caller.msg("Simulation service is not configured.")
                return
            deferred = service.step(force=True)
            deferred.addCallback(lambda events: self.caller.msg(f"Completed step: {len(events)} results."))
            return deferred
        elif operation == "takeover":
            target = world._find(argument.strip())
            account = self.caller.account if hasattr(self.caller, "account") else self.caller
            if target is None or not target.db.is_actor or not target.access(account, "puppet"):
                self.caller.msg("Character unavailable or takeover denied.")
                return
            account.puppet_object(self.session, target)
            if account.get_puppet(self.session) == target:
                world.control(object_id(target), True)
                self.caller.msg(f"Human control: {object_id(target)}.")
        elif operation == "release":
            actor = self.caller
            if not actor.db.is_actor or actor.account is None:
                self.caller.msg("You are not controlling an autonomous character.")
                return
            actor.account.unpuppet_object(self.session)
            world.control(object_id(actor), False)
        else:
            self.caller.msg(json.dumps({"paused": world.paused, **world.public_state()}))


class CmdWorldAction(Command):
    """act <JSON action>, e.g. act {"kind":"take","target":"ticket"}

    Structured actions produce the same event history as agent actions.
    Ordinary Evennia movement/look/chat remain available for roleplay.
    """
    key = "act"
    locks = "cmd:all()"

    def func(self):
        world = _world(self.caller)
        if world is None or not self.caller.db.is_actor:
            self.caller.msg("Take over a simulation character first.")
            return
        try:
            proposal = json.loads(self.args)
            if not isinstance(proposal, dict):
                raise TypeError("Expected an action object")
        except (ValueError, TypeError) as error:
            self.caller.msg(f"Invalid action: {error}")
            return
        proposal["human"] = True
        result = world.execute(object_id(self.caller), proposal)
        service = world.root.ndb.simulation
        if service:
            service.flush_events()
        self.caller.msg(result.get("event", {}).get("text") or result["reason"])


class CharacterCmdSet(DefaultCharacterCmdSet):
    def at_cmdset_creation(self):
        super().at_cmdset_creation()
        self.add(CmdSimulation())
        self.add(CmdWorldAction())


class AccountCmdSet(DefaultAccountCmdSet):
    def at_cmdset_creation(self):
        super().at_cmdset_creation()
        self.add(CmdSimulation())
