"""Inference runs in parallel workers; accepted actions execute on the reactor."""
from __future__ import annotations

from typing import Protocol

from twisted.internet import defer, threads

from novel.engine.actor import (
    Attempt,
    Provider,
    RepetitionDetector,
    circumstances,
    decide_with_memory,
)
from novel.models import CharacterSheet


class World(Protocol):
    paused: bool
    def actor_ids(self) -> list[str]: ...
    def observe(self, actor_id: str) -> dict: ...
    def execute(self, actor_id: str, proposal: dict, expected_generation: int | None = None) -> dict: ...
    def is_human(self, actor_id: str) -> bool: ...
    def generation(self, actor_id: str) -> int: ...
    def advance(self, seconds: int = 60) -> list[dict]: ...
    def public_state(self) -> dict: ...
    def intervene(self, identifier: str) -> dict: ...
    def pending_events(self) -> list[dict]: ...
    def acknowledge(self, event_id: str) -> None: ...


class StateStore(Protocol):
    def identity(self, actor: str) -> dict | None: ...
    def save_identity(self, actor: str, sheet: dict) -> object: ...
    def memory(self, actor: str) -> dict | None: ...
    def save_memory(self, actor: str, summary: str, through_event: str) -> None: ...
    def events(self, actor: str | None = None, **kwargs: object) -> list[dict]: ...
    def append_event(self, event: dict) -> str: ...
    def attempts(self, actor: str, limit: int = 24) -> list[dict]: ...
    def record_attempt(self, actor: str, proposal: dict, circumstance: str, redundant: bool) -> None: ...


class Simulation:
    def __init__(self, world: World, store: StateStore, provider: Provider,
                 sheets: list[CharacterSheet], seconds_per_round: int = 60):
        self.world, self.store, self.provider = world, store, provider
        self.seconds_per_round = seconds_per_round
        self.busy = False
        self.repetition = RepetitionDetector()
        self.flush_events()
        for sheet in sheets:
            if store.identity(sheet.id) is None:
                store.save_identity(sheet.id, sheet.model_dump())
            self.repetition.attempts[sheet.id] = [Attempt(a["proposal"]["kind"],
                a["proposal"].get("target"), a["proposal"].get("content", ""), a["circumstance"])
                for a in store.attempts(sheet.id)]

    def flush_events(self) -> None:
        for event in self.world.pending_events():
            self.store.append_event(event)
            self.world.acknowledge(event["event_id"])

    def pause(self) -> None:
        self.world.paused = True

    def resume(self) -> None:
        self.world.paused = False

    def step(self, force: bool = False) -> defer.Deferred:
        if self.busy or (self.world.paused and not force):
            return defer.succeed([])
        self.flush_events()
        requests = []
        snapshots = []
        # Finish all ORM/store snapshots before any worker starts.
        for actor in self.world.actor_ids():
            if self.world.is_human(actor):
                continue
            identity = self.store.identity(actor)
            if identity is None:
                continue
            sheet = CharacterSheet.model_validate(identity)
            observation = self.world.observe(actor)
            observation['own_attempts'] = self.store.attempts(actor, limit=12)
            snapshots.append((actor, observation, self.world.generation(actor), sheet,
                              self.store.memory(actor), self.store.events(actor=actor)))
        self.busy = True
        for actor, observation, generation, sheet, memory, history in snapshots:
            task = threads.deferToThread(decide_with_memory, self.provider, sheet, observation, memory, history)
            requests.append((actor, observation, generation, task))
        result = defer.DeferredList([row[3] for row in requests], consumeErrors=True)

        def apply(results: list) -> list[dict]:
            accepted = []
            if self.world.paused and not force:
                return [{"accepted": False, "reason": "paused_during_inference"}]
            # Stable actor order resolves same-resource contests deterministically.
            for (actor, observation, generation, _), (ok, value) in zip(requests, results):
                if not ok:
                    accepted.append({'actor': actor, 'accepted': False, 'reason': 'inference_failed'})
                    continue
                if self.world.is_human(actor) or self.world.generation(actor) != generation:
                    accepted.append({'actor': actor, 'accepted': False, 'reason': 'control_changed'})
                    continue
                value, memory_update = value
                if memory_update:
                    self.store.save_memory(actor, memory_update['summary'], memory_update['through_event'])
                repeat = self.repetition.observe(actor, value, observation)
                outcome = self.world.execute(actor, value.model_dump(), expected_generation=generation)
                self.store.record_attempt(actor, {**value.model_dump(),
                    "_accepted": outcome["accepted"], "_outcome": outcome.get("reason", "")},
                    circumstances(observation), repeat)
                outcome['redundant'] = repeat
                event = outcome.get('event')
                if event:
                    self.store.append_event(event)
                    self.world.acknowledge(event['event_id'])
                accepted.append(outcome)
            for event in self.world.advance(self.seconds_per_round):
                self.store.append_event(event)
                self.world.acknowledge(event['event_id'])
            return accepted

        def direct(outcomes: list[dict]) -> object:
            from novel.engine.director import diagnose, supervise
            if self.world.paused and not force:
                return outcomes
            state = self.world.public_state()
            inputs = (self.store.events(public_only=True, limit=16),
                      state.get('objectives', []), state.get('requests', []),
                      state.get('delayed_events', []), state.get('interventions', []))
            if diagnose(*inputs)['cause'] == 'meaningful_progress':
                return outcomes
            task = threads.deferToThread(supervise, *inputs, self.provider)

            def intervene(diagnosis: dict) -> list[dict]:
                if self.world.paused and not force:
                    return outcomes
                if diagnosis.get('eligible') and diagnosis.get('intervention_id'):
                    outcome = self.world.intervene(diagnosis['intervention_id'])
                    if outcome.get('event'):
                        self.flush_events()
                    outcomes.append({'director': diagnosis, **outcome})
                return outcomes

            task.addCallback(intervene)
            # Provider failure cannot discard already accepted world actions.
            task.addErrback(lambda failure: outcomes)
            return task

        def release(value: object) -> object:
            self.busy = False
            return value

        result.addCallback(apply)
        result.addCallback(direct)
        result.addBoth(release)
        return result
