"""Five bounded real calls against synthetic data; never approves a manuscript."""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

from openai import APIError

from novel.engine.narrator import compose_scene, prose_issues, revise_scene
from novel.infra.export import atomic_text
from novel.infra.llm import LLM
from novel.models import ActionProposal


class BoundedProvider:
    def __init__(self, llm: LLM, budget: int = 5):
        self.llm = llm
        self.budget = budget
        self.requests = 0

    def complete(self, prefix: str, payload: object) -> str:
        if self.requests >= self.budget:
            raise RuntimeError("smoke request budget exhausted")
        self.requests += 1
        return self.llm.complete(prefix, payload, max_tokens=768)


def replay_world(report_path: Path, scenario_path: Path) -> int:
    """Replay accepted proposals against a fresh, in-memory real Evennia world."""
    report_path, scenario_path = report_path.resolve(), scenario_path.resolve()
    import django
    from django.conf import settings
    from django.core.management import call_command

    if settings.configured:
        raise RuntimeError("world replay requires a fresh standalone process")
    os.environ["DJANGO_SETTINGS_MODULE"] = "novel.world.test_settings"
    django.setup()
    import evennia
    evennia._init()
    from novel.world.setup import setup_world

    if settings.DATABASES["default"]["NAME"] != ":memory:":
        raise RuntimeError("world replay must use isolated in-memory persistence")
    call_command("migrate", verbosity=0, interactive=False)
    world = setup_world(json.loads(scenario_path.read_text()))
    report = json.loads(report_path.read_text())
    outcomes = []
    for item in report.get("accepted_actions", []):
        action = ActionProposal.model_validate(item["action"]).model_dump()
        outcome = world.execute(item["actor"], action)
        outcomes.append({"actor": item["actor"], "kind": action["kind"],
                         "accepted": outcome["accepted"], "reason": outcome.get("reason", "")})
    report["evennia_replay"] = {"database": "isolated-memory", "outcomes": outcomes,
        "world_revision": world.revision, "extra_inference_requests": 0}
    atomic_text(report_path, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report["evennia_replay"], indent=2))
    return 0


def run(provider: BoundedProvider, scenario: dict, result: dict) -> dict:
    accepted, invalid = [], []
    result.update(accepted_actions=accepted, invalid_actions=invalid)
    for sheet in scenario["sheets"][:2]:
        observation = {"location": "jetty" if sheet["id"] == "mei" else "shed",
            "public_situation": "The last ferry leaves soon. One ticket remains.",
            "visible_objects": ["radio", "ticket"] if sheet["id"] == "rafi" else [],
            "visible_exits": ["shed"] if sheet["id"] == "mei" else ["jetty"]}
        prefix = ("Act only as this fictional character using only their observations. "
            "Choose one consequential action. Do not invent objects or other responses. "
            "Return only one JSON object, no analysis. /no_think\nIdentity: "
            + json.dumps(sheet, sort_keys=True) + "\nSchema: "
            + json.dumps(ActionProposal.model_json_schema(), sort_keys=True))
        try:
            action = ActionProposal.model_validate_json(provider.complete(prefix, observation))
            accepted.append({"actor": sheet["id"], "action": action.model_dump()})
        except (ValueError, TypeError) as error:
            invalid.append({"actor": sheet["id"], "error": type(error).__name__})
    events = [
        {"id": "smoke-1", "actor": "mei", "kind": "move", "text":
         "Mei enters the ticket shed to collect the only remaining ferry ticket.",
         "location": "shed", "witnesses": ["mei", "rafi"], "public": True,
         "consequential": True},
        {"id": "smoke-2", "actor": "rafi", "kind": "refuse", "text":
         "Rafi refuses to surrender the ticket because he has promised it to his sister.",
         "location": "shed", "witnesses": ["mei", "rafi"], "public": True,
         "consequential": True},
        {"id": "smoke-3", "actor": "world", "kind": "deadline", "text":
         "The final ferry horn sounds. The ferry remains at the jetty for now.",
         "location": "shed", "witnesses": ["mei", "rafi"], "public": True,
         "consequential": True},
    ]
    scene = compose_scene(events, "mei", "shed", provider)
    if scene is None:
        raise RuntimeError("synthetic canonical beats were not selected")
    result.update(before=scene.draft.prose, critique=scene.critique,
                  draft_issues=list(scene.issues))
    revised = revise_scene(scene, "Keep the ticket dispute unresolved. Make urgency concrete. "
        "Trim exposition. Mei is practical; Rafi is protective. Do not add facts.", provider)
    return {"accepted_actions": accepted, "invalid_actions": invalid,
        "draft_issues": list(scene.issues), "revision_issues": list(prose_issues(revised.draft.prose)),
        "before": scene.draft.prose, "critique": scene.critique,
        "after": revised.draft.prose, "source_event_ids": list(revised.draft.source_event_ids),
        "human_approved": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="mlx-community/Qwen3-8B-4bit")
    parser.add_argument("--base-url", default="http://localhost:8080/v1")
    parser.add_argument("--scenario", type=Path, default=Path("examples/last-ferry.json"))
    parser.add_argument("--output", type=Path, default=Path(".release-work/inference-smoke.json"))
    parser.add_argument("--replay-world", action="store_true",
                        help="Replay existing report proposals in an isolated real Evennia world; no inference")
    args = parser.parse_args()
    if args.replay_world:
        return replay_world(args.output, args.scenario)
    started = time.monotonic()
    provider = BoundedProvider(LLM(args.model, "local", args.base_url))
    result = {"model": args.model, "provider": "local-openai-compatible",
        "timestamp_utc": datetime.now(UTC).isoformat(), "human_approved": False}
    exit_code = 0
    try:
        result.update(run(provider, json.loads(args.scenario.read_text()), result))
        result["status"] = "passed" if not result["invalid_actions"] else "failed-action-validation"
        exit_code = int(bool(result["invalid_actions"]))
    except (APIError, OSError, ValueError, TypeError, RuntimeError) as error:
        # Avoid provider exception bodies: endpoints can include credential-bearing URLs.
        result.update(status="failed", error_type=type(error).__name__)
        exit_code = 1
    result.update(request_count=provider.requests, elapsed_seconds=round(time.monotonic() - started, 2))
    result.update(accepted_action_count=len(result.get("accepted_actions", [])),
                  invalid_action_count=len(result.get("invalid_actions", [])))
    atomic_text(args.output, json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({key: value for key, value in result.items()
        if key not in {"before", "after", "critique", "accepted_actions"}}, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
