"""One bounded real-inference round in a disposable persistent Evennia world."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import threading
import time
from pathlib import Path

from openai import APIError

from novel.infra.llm import LLM
from novel.models import ActionProposal


class MeteredProvider:
    def __init__(self, model: str, base_url: str):
        self.llm = LLM(model, "local", base_url)
        self.lock = threading.Lock()
        self.requests: list[dict] = []
        self.active = 0
        self.max_active = 0

    def complete(self, prefix: str, payload: object) -> str:
        with self.lock:
            if len(self.requests) >= 4:
                raise RuntimeError("four-request smoke budget exhausted")
            request = {"started": time.monotonic(), "status": "inflight"}
            self.requests.append(request)
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            text = self.llm.complete(prefix, payload, max_tokens=1024)
            try:
                proposal = ActionProposal.model_validate_json(text)
                request.update(status="schema-valid", proposal=proposal.model_dump())
            except ValueError:
                request.update(status="schema-invalid")
            return text
        except (APIError, RuntimeError, ValueError, TypeError, OSError) as error:
            request.update(status="provider-failed", error_type=type(error).__name__)
            raise
        finally:
            with self.lock:
                self.active -= 1
                request["elapsed_seconds"] = round(time.monotonic() - request.pop("started"), 2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=Path("examples/last-ferry.json"))
    parser.add_argument("--output", type=Path, default=Path(".release-work/postfix-smoke.json"))
    parser.add_argument("--model", default="mlx-community/Qwen3-8B-4bit")
    parser.add_argument("--base-url", default="http://localhost:8080/v1")
    args = parser.parse_args()
    scenario_path, output = args.scenario.resolve(), args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="postfix-world-", dir=output.parent))
    scenario = json.loads(scenario_path.read_text())
    os.environ["DJANGO_SETTINGS_MODULE"] = "novel.world.test_settings"

    import django
    from django.conf import settings
    from django.core.management import call_command

    settings.DATABASES["default"]["NAME"] = str(directory / "evennia.sqlite3")
    django.setup()
    call_command("migrate", verbosity=0, interactive=False)
    import evennia
    evennia._init()

    from twisted.internet.task import react
    from twisted.python.failure import Failure

    from novel.engine.simulation import Simulation
    from novel.infra.database import Store
    from novel.infra.export import atomic_text
    from novel.models import CharacterSheet
    from novel.world.setup import setup_world

    provider = MeteredProvider(args.model, args.base_url)
    world = setup_world(scenario)
    store = Store(directory / "story.sqlite3")
    simulation = Simulation(world, store, provider,
                            [CharacterSheet.model_validate(s) for s in scenario["sheets"]])
    before = {actor: world.observe(actor)["location"] for actor in world.actor_ids()}

    def run(reactor):
        started = time.monotonic()
        pending = simulation.step(force=True)
        pending.addTimeout(180, reactor)

        def finished(result):
            failed = isinstance(result, Failure)
            simulation.flush_events()
            events = store.events()
            attempts = {actor: store.attempts(actor) for actor in world.actor_ids()}
            store.close()
            recovered = Store(directory / "story.sqlite3")
            recovered_count = len(recovered.events())
            recovered.close()
            outcomes = [] if failed else result
            report = {"status": "failed" if failed else "completed",
                "error_type": result.type.__name__ if failed else None,
                "provider": "local-openai-compatible", "model": args.model,
                "request_count": len(provider.requests), "requests": provider.requests,
                "max_concurrent_requests": provider.max_active,
                "schema_valid": sum(r["status"] == "schema-valid" for r in provider.requests),
                "schema_invalid": sum(r["status"] == "schema-invalid" for r in provider.requests),
                "provider_failures": sum(r["status"] == "provider-failed" for r in provider.requests),
                "world_accepted": sum(bool(o.get("accepted")) for o in outcomes),
                "world_rejected": sum(not o.get("accepted", False) for o in outcomes),
                "outcomes": outcomes, "attempts": attempts, "events": events,
                "world_revision": world.revision, "world_time": world.time,
                "before_locations": before,
                "after_locations": {actor: world.observe(actor)["location"] for actor in world.actor_ids()},
                "persisted_event_count_on_reopen": recovered_count,
                "pending_outbox_count": len(world.pending_events()),
                "elapsed_seconds": round(time.monotonic() - started, 2),
                "database_scope": "new-disposable-persistent-files", "human_approved": False}
            atomic_text(output, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            print(json.dumps({k: v for k, v in report.items()
                if k not in {"requests", "outcomes", "attempts", "events"}}, indent=2))
            return result if failed else None

        pending.addBoth(finished)
        return pending

    react(run)


if __name__ == "__main__":
    main()
