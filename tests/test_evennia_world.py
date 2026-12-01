"""Real ORM tests: django test tests.test_evennia_world --settings=... ."""
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

# Ordinary pytest runs pure tests; the explicit Django test runner owns this DB.
if not os.environ.get("DJANGO_SETTINGS_MODULE"):
    raise unittest.SkipTest("run with Django settings novel.world.test_settings")

import evennia
from django.test import TestCase

evennia._init()

from evennia.utils.test_resources import EvenniaCommandTest

from novel.world.adapter import EvenniaWorld
from novel.world.setup import setup_world


def scenario():
    return {"id": "integration", "rooms": [
        {"id": "hall", "name": "Hall", "description": "Public hall."},
        {"id": "office", "name": "Office", "description": "A remote office."}],
        "characters": [{"id": "a", "name": "A", "location": "hall", "contacts": ["c"]},
                       {"id": "b", "name": "B", "location": "hall"},
                       {"id": "c", "name": "C", "location": "office"}],
        "objects": [{"id": "key", "name": "Key", "location": "hall", "description": "Brass key."},
                    {"id": "secret", "name": "Secret", "location": "hall", "hidden": True},
                    {"id": "lever", "name": "Lever", "location": "hall", "use_effect": {
                        "resource": "power", "amount": -1, "description": "The lights go out."}}],
        "exits": [{"id": "door", "name": "office", "from": "hall", "to": "office"}],
        "resources": {"power": 2}, "pressures": [{"id": "deadline", "at": 120,
            "description": "The ferry departs.", "resource": "power", "amount": -1}],
        "interventions": [{"id": "rain", "type": "environmental", "eligible": True,
                           "description": "Rain drums against the roof."}]}


class WorldIntegrationTests(TestCase):
    def setUp(self):
        self.world = setup_world(scenario())

    def test_spatial_and_private_observations(self):
        self.world._actor("b").db.secret = "private identity"
        observation = self.world.observe("a")
        self.assertEqual({value["id"] for value in observation["entities"]}, {"b", "key", "lever"})
        self.assertNotIn("private identity", str(observation))
        self.assertNotIn("secret", str(observation))
        self.assertFalse(self.world.execute("a", {"kind": "whisper", "target": "c", "content": "hi"})["accepted"])
        result = self.world.execute("a", {"kind": "whisper", "target": "b", "content": "private"})
        self.assertEqual(result["event"]["witnesses"], ["a", "b"])
        self.assertFalse(result["event"]["public"])

    def test_conflicting_take_has_one_winner(self):
        self.assertTrue(self.world.execute("a", {"kind": "take", "target": "key"})["accepted"])
        self.assertFalse(self.world.execute("b", {"kind": "take", "target": "key"})["accepted"])
        self.assertEqual(self.world._find("key").location, self.world._actor("a"))

    def test_movement_uses_exit_locks(self):
        door = self.world._find("door")
        door.locks.add("traverse:false()")
        self.assertFalse(self.world.execute("a", {"kind": "move", "target": "door"})["accepted"])
        door.locks.add("traverse:all()")
        self.assertTrue(self.world.execute("a", {"kind": "move", "target": "door"})["accepted"])
        self.assertEqual(self.world.observe("a")["location"], "office")

    def test_time_pressure_and_idempotent_restart(self):
        from evennia.utils.idmapper.models import flush_cache

        self.assertEqual(self.world.advance(60), [])
        events = self.world.advance(60)
        self.assertEqual(len(events), 1)
        flush_cache()
        restored = setup_world(scenario())
        self.assertEqual(restored.time, 120)
        self.assertEqual(restored.observe("a")["resources"]["power"], 1)
        self.assertEqual(restored.advance(60), [])

    def test_changed_definition_fails_closed(self):
        changed = scenario()
        changed["resources"]["power"] = 100
        with self.assertRaises(ValueError):
            setup_world(changed)

    def test_takeover_invalidates_inflight_proposals_and_release_keeps_location(self):
        actor = self.world._actor("a")
        original = actor.location
        generation = self.world.generation("a")
        self.world.control("a", True)
        self.assertFalse(self.world.execute("a", {"kind": "wait"}, expected_generation=generation)["accepted"])
        self.assertFalse(self.world.execute("a", {"kind": "wait"})["accepted"])
        actor.at_post_unpuppet()
        self.assertFalse(self.world.is_human("a"))
        self.assertEqual(actor.location, original)
        self.assertTrue(self.world.execute("a", {"kind": "wait"})["accepted"])

    def test_request_delivery_and_response(self):
        result = self.world.execute("a", {"kind": "request", "target": "c", "content": "Send help"})
        self.assertTrue(result["accepted"])
        inbox = self.world.observe("c")["inbox"]
        self.assertEqual(inbox[0]["status"], "delivered")
        self.world._actor("c").db.contacts = ["a"]
        result = self.world.execute("c", {"kind": "respond", "target": "a", "content": "Coming",
                                          "request_id": inbox[0]["id"]})
        self.assertTrue(result["accepted"])
        self.assertEqual(self.world.root.db.requests[0]["status"], "answered")
        self.assertEqual(self.world.public_state()["requests"], [])

    def test_outbox_survives_sink_failure(self):
        sink = Mock(side_effect=RuntimeError("journal temporarily unavailable"))
        world = EvenniaWorld(self.world.root, sink)
        with self.assertRaises(RuntimeError):
            world.execute("a", {"kind": "take", "target": "key"})
        recovered = EvenniaWorld(self.world.root)
        self.assertEqual(recovered._find("key").location, recovered._actor("a"))
        pending = recovered.pending_events()
        self.assertEqual(len(pending), 1)
        self.assertIsInstance(pending[0]["witnesses"], list)
        json.dumps(pending)
        recovered.acknowledge(pending[0]["event_id"])
        self.assertEqual(recovered.pending_events(), [])

    def test_persisted_outbox_replays_into_real_journal(self):
        from evennia.utils.idmapper.models import flush_cache

        from novel.engine.simulation import Simulation
        from novel.infra.database import Store

        self.world.execute("a", {"kind": "take", "target": "key"})
        self.assertNotIsInstance(self.world.root.db.outbox[0]["witnesses"], list)
        flush_cache()
        recovered = setup_world(scenario())
        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "story.sqlite3")
            try:
                Simulation(recovered, store, Mock(), [])
                self.assertEqual(len(store.events()), 1)
                self.assertEqual(store.events()[0]["witnesses"], ["a", "b"])
                self.assertEqual(recovered.pending_events(), [])
                Simulation(recovered, store, Mock(), [])
                self.assertEqual(len(store.events()), 1)
            finally:
                store.close()

    def test_inspection_share_thought_and_use(self):
        self.assertFalse(self.world.execute("a", {"kind": "share", "target": "key"})["accepted"])
        result = self.world.execute("a", {"kind": "investigate", "target": "key"})
        self.assertTrue(result["event"]["consequential"])
        again = self.world.execute("a", {"kind": "inspect", "target": "key"})
        self.assertFalse(again["event"]["consequential"])
        self.assertTrue(self.world.execute("a", {"kind": "share", "target": "key"})["accepted"])
        thought = self.world.execute("a", {"kind": "think", "content": "I know the secret"})["event"]
        self.assertEqual(thought["witnesses"], ["a"])
        self.assertFalse(thought["public"])
        self.assertTrue(self.world.execute("a", {"kind": "use", "target": "lever"})["accepted"])
        self.assertFalse(self.world.execute("a", {"kind": "use", "target": "lever"})["accepted"])

    def test_director_is_allowlisted_and_once_only(self):
        self.assertFalse(self.world.intervene("invented-victory")["accepted"])
        self.assertTrue(self.world.intervene("rain")["accepted"])
        self.assertFalse(self.world.intervene("rain")["accepted"])

    def test_native_actions_are_journaled(self):
        actor = self.world._actor("a")
        actor.at_say("Time to act.", msg_self=True)
        self.assertEqual(self.world.pending_events()[-1]["kind"], "speak")
        actor.move_to(self.world._find("office"), quiet=True)
        self.assertEqual(self.world.pending_events()[-1]["kind"], "move")

    def test_clock_does_not_overlap(self):
        from twisted.internet.defer import Deferred

        from novel.world.scripts import SimulationClock
        clock = evennia.create_script(SimulationClock, obj=self.world.root, autostart=False)
        deferred = Deferred()
        service = Mock()
        service.world.paused = False
        service.step.return_value = deferred
        self.world.root.ndb.simulation = service
        clock.at_repeat()
        clock.at_repeat()
        self.assertEqual(service.step.call_count, 1)
        deferred.callback([])
        clock.at_repeat()
        self.assertEqual(service.step.call_count, 2)

    def test_real_inference_proposals_against_demo_world(self):
        from novel.config import load_scenario
        world = setup_world(load_scenario(Path(__file__).parents[1] / "examples/last-ferry.json"))
        # Actual bounded Qwen3-8B proposals, not assumed world successes.
        request = world.execute("mei", {"kind": "request", "target": "ticket seller",
                                        "content": "Get me that ticket."})
        conceal = world.execute("rafi", {"kind": "conceal", "target": "under the counter",
                                         "object_id": "ticket", "content": ""})
        self.assertFalse(request["accepted"])
        self.assertFalse(conceal["accepted"])
        self.assertTrue(world.execute("rafi", {"kind": "take", "target": "ticket"})["accepted"])
        self.assertTrue(world.execute("mei", {"kind": "move", "target": "shed-door"})["accepted"])
        self.assertFalse(world.execute("mei", {"kind": "take", "target": "ticket"})["accepted"])
        self.assertEqual(len(world.advance(300)), 2)


class HumanCommandIntegrationTests(EvenniaCommandTest):
    def setUp(self):
        super().setUp()
        self.world = setup_world(scenario())

    def test_command_takeover_release_and_native_action_dispatch(self):
        from novel.world.commands import CmdSimulation
        actor = self.world._actor("a")
        location = actor.location
        self.call(CmdSimulation(), "takeover a", caller=self.char1)
        self.assertEqual(self.account.get_puppet(self.session), actor)
        self.assertTrue(self.world.is_human("a"))
        pending = actor.execute_cmd("get Key", session=self.session)
        self.assertTrue(pending.called)
        self.assertEqual(self.world._find("key").location, actor)
        self.assertEqual(self.world.pending_events()[-1]["kind"], "take")
        self.call(CmdSimulation(), "release", caller=actor)
        self.assertFalse(self.world.is_human("a"))
        self.assertEqual(actor.location, location)
        self.assertIsNone(self.account.get_puppet(self.session))

    def test_takeover_denied_by_puppet_lock(self):
        from novel.world.commands import CmdSimulation
        actor = self.world._actor("a")
        actor.locks.add("puppet:false()")
        self.call(CmdSimulation(), "takeover a", "Character unavailable or takeover denied.", caller=self.char1)
        self.assertFalse(self.world.is_human("a"))
