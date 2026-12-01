"""Persistence and provider tests with synthetic facts and no network."""

import sqlite3

import pytest

from novel.infra.database import Store
from novel.infra.export import export_approved
from novel.infra.llm import LLM, clean_output
from novel.narrative import Beat, Draft


def event(identity="1", actor="ada", witnesses=None):
    return {
        "id": identity,
        "actor": actor,
        "kind": "inspect",
        "text": "A ferry ticket.",
        "witnesses": witnesses or [actor],
        "public": False,
        "consequential": True,
        "world_revision": 1,
        "location": "dock",
    }


def test_event_history_recovery_idempotency_and_isolation(tmp_path):
    path = tmp_path / "story.sqlite3"
    store = Store(path)
    assert store.append_event(event()) == "1"
    store.append_event(event())
    assert len(store.events()) == 1
    assert store.events("bo") == []
    assert store.events(public_only=True) == []
    with pytest.raises(ValueError):
        store.append_event({**event(), "text": "Forged"})
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("DELETE FROM story_events")
    store.close()
    recovered = Store(path)
    assert recovered.events("ada")[0]["text"] == "A ferry ticket."
    recovered.close()


def test_actor_identity_and_memory_scopes(tmp_path):
    store = Store(tmp_path / "story.sqlite3")
    store.save_identity("ada", {"secret": "fare hidden"})
    assert store.identity("bo") is None
    store.save_identity("ada", {"secret": "fare hidden"})
    with pytest.raises(ValueError):
        store.save_identity("ada", {"secret": "regenerated"})
    store.append_event(event())
    with pytest.raises(ValueError):
        store.save_memory("bo", "stolen knowledge", "1")
    store.save_memory("ada", "I found a ticket.", "1")
    assert store.memory("bo")["summary"] == ""
    store.save_objectives("ada", ["catch ferry"])
    assert store.objectives("bo") == []
    store.close()


def test_editorial_revisions_require_exact_latest_human_decision(tmp_path):
    store = Store(tmp_path / "story.sqlite3")
    store.append_event(event())
    beats = (Beat("1", "dock", "ada", "A ferry ticket.", frozenset({"ada"})),)
    draft = Draft.create("ada", "She found a ticket.", beats)
    store.save_draft("dock", draft)
    output = tmp_path / "approved.md"
    with pytest.raises(PermissionError):
        export_approved(store, "dock", output)
    assert not output.exists()
    store.review("dock", draft.revision_id, "approve", "human", "Keep it")
    export_approved(store, "dock", output)
    assert output.read_text() == draft.prose + "\n"
    revised = Draft.create(
        "ada", "She pocketed the ferry ticket.", beats, draft.revision_id
    )
    store.save_draft("dock", revised)
    with pytest.raises(PermissionError):
        store.approved("dock")
    store.review("dock", revised.revision_id, "approve", "human")
    store.review("dock", revised.revision_id, "revise", "human", "Too much invention")
    with pytest.raises(PermissionError):
        store.approved("dock")
    assert len(store.reviews("dock")) == 3
    assert len(store.drafts("dock")) == 2
    store.close()


def test_legacy_db_paths_refused(tmp_path):
    with pytest.raises(ValueError):
        Store(tmp_path / "world_spatial.sqlite3")


def test_evennia_event_id_replays_idempotently(tmp_path):
    store = Store(tmp_path / "story.sqlite3")
    value = event()
    value["event_id"] = value.pop("id")
    assert store.append_event(value) == "1"
    assert store.append_event(value) == "1"
    assert store.events()[0]["event_id"] == store.events()[0]["id"] == "1"
    store.close()


def test_attempt_history_is_scoped_durable_and_immutable(tmp_path):
    path = tmp_path / "story.sqlite3"
    store = Store(path)
    store.record_attempt(
        "ada", {"kind": "request", "target": "bo"}, "ferry-waiting", False
    )
    store.record_attempt("bo", {"kind": "wait"}, "ferry-waiting", False)
    store.record_attempt(
        "ada", {"kind": "request", "target": "bo"}, "ferry-waiting", True
    )
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("UPDATE story_attempts SET actor='bo'")
    assert len(store.attempts("ada")) == 2
    assert store.attempts("ada", 1)[0]["redundant"] is True
    store.close()
    store = Store(path)
    assert len(store.attempts("bo")) == 1
    assert store.attempts("nobody") == []
    assert store.attempts("ada")[0]["circumstance"] == "ferry-waiting"
    store.close()


def test_approval_export_blocks_simulation_terminology(tmp_path):
    store = Store(tmp_path / "story.sqlite3")
    store.append_event(event())
    beats = (Beat("1", "dock", "ada", "Ticket", frozenset({"ada"})),)
    draft = Draft.create("ada", "Two investigation ticks elapsed.", beats)
    store.save_draft("dock", draft)
    store.review("dock", draft.revision_id, "approve", "human")
    with pytest.raises(PermissionError):
        store.approved("dock")
    store.close()


def test_provider_cleanup_and_json_guard():
    assert (
        clean_output('<think>private</think>```json\n{"kind":"wait"}\n```')
        == '{"kind":"wait"}'
    )
    client = LLM()
    client.complete = lambda *args: "[]"
    with pytest.raises(TypeError):
        client.complete_json("stable", {"observations": []})


def test_responses_stream_keeps_prefix_and_disables_remote_storage(monkeypatch):
    from types import SimpleNamespace

    import novel.infra.llm as module

    calls = {}

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def __iter__(self):
            return iter(
                [
                    SimpleNamespace(
                        type="response.output_text.delta", delta='{"kind":"wait"}'
                    )
                ]
            )

        def get_final_response(self):
            return SimpleNamespace(status="completed")

    class Client:
        def __init__(self, **kwargs):
            calls["options"] = kwargs
            self.responses = self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def stream(self, **kwargs):
            calls["request"] = kwargs
            return Stream()

    monkeypatch.setattr(module, "OpenAI", Client)
    assert LLM().complete_json("stable persona", {"room": "dock"}) == {"kind": "wait"}
    assert calls["options"]["max_retries"] == 0
    assert calls["request"]["store"] is False
    assert calls["request"]["instructions"] == "stable persona"
    assert calls["request"]["input"] == '{"room": "dock"}'


def test_local_chat_stream_cleanup_and_context_boundary(monkeypatch):
    from types import SimpleNamespace

    import novel.infra.llm as module

    calls = {}

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    class LocalStream(Stream):
        def __iter__(self):
            chunks = [
                "<think>planning</think>",
                "```json\n",
                '{"kind":"wait"}',
                "\n```",
            ]
            return iter(
                [
                    SimpleNamespace(
                        choices=[SimpleNamespace(delta=SimpleNamespace(content=part))]
                    )
                    for part in chunks
                ]
            )

    class Client:
        def __init__(self, **kwargs):
            calls["options"] = kwargs
            self.chat = SimpleNamespace(completions=self)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def create(self, **kwargs):
            calls["request"] = kwargs
            return LocalStream()

    monkeypatch.setattr(module, "OpenAI", Client)
    value = LLM("Qwen", "local", "http://localhost:8080/v1").complete_json(
        "stable persona", {"own_observations": ["ticket"]}
    )
    assert value == {"kind": "wait"}
    assert calls["options"]["api_key"] == "local"
    assert calls["request"]["messages"][0]["content"] == "stable persona"
    assert (
        calls["request"]["messages"][1]["content"] == '{"own_observations": ["ticket"]}'
    )


@pytest.mark.parametrize(
    "kind,inputs,result",
    [
        ("short_pnl", ["184.20", "161.70", "120", "100"], "270000"),
        ("long_pnl", ["184.20", "161.70", "120", "100"], "-270000"),
        ("difference", ["0.3", "0.2"], "0.1"),
        (
            "elapsed_ms",
            ["2038-01-01T00:00:00.000100+08:00", "2038-01-01T00:00:00.001200+08:00"],
            "1.1",
        ),
    ],
)
def test_migrated_calculation_parity(kind, inputs, result):
    from novel.infra.evidence import Calculation

    Calculation(kind=kind, inputs=inputs, result=result).verify()


@pytest.mark.parametrize(
    "inputs,result",
    [
        (["NaN", "1"], "NaN"),
        (["1", "0"], "Infinity"),
        (["1,000", "1"], "999"),
        (["1", "0"], "2"),
        (["1"], "1"),
    ],
)
def test_invalid_calculation_rejected(inputs, result):
    from novel.infra.evidence import Calculation

    with pytest.raises(ValueError):
        Calculation(kind="difference", inputs=inputs, result=result).verify()


def test_scene_metadata_is_durable_immutable_and_blocks_approval(tmp_path):
    path = tmp_path / "story.sqlite3"
    store = Store(path)
    store.append_event(event())
    beats = (Beat("1", "dock", "ada", "Ticket", frozenset({"ada"})),)
    draft = Draft.create("ada", "I take the ferry ticket.", beats)
    store.save_draft("dock", draft)
    metadata = {
        "critique": "Wrong viewpoint and invented action.",
        "notes": "Preserve fact.",
        "perspective": "limited-third",
        "issues": ["first-person narration"],
        "source_event_ids": ["1"],
    }
    store.save_scene_metadata("dock", draft.revision_id, metadata)
    store.save_scene_metadata("dock", draft.revision_id, metadata)
    with pytest.raises(ValueError):
        store.save_scene_metadata("dock", draft.revision_id, {**metadata, "issues": []})
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("DELETE FROM story_scene_metadata")
    with pytest.raises(PermissionError):
        store.review("dock", draft.revision_id, "approve", "human")
    store.review("dock", draft.revision_id, "revise", "human", "Correct viewpoint")
    store.close()
    store = Store(path)
    assert store.scene_metadata("dock")[0]["critique"] == metadata["critique"]
    assert store.scene_metadata("dock")[0]["perspective"] == "limited-third"
    store.close()


def test_local_chat_refuses_truncated_completion(monkeypatch):
    from types import SimpleNamespace

    import novel.infra.llm as module

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def __iter__(self):
            return iter(
                [
                    SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                delta=SimpleNamespace(content="unfinished critique"),
                                finish_reason="length",
                            )
                        ]
                    )
                ]
            )

    class Client:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def create(self, **kwargs):
            return Stream()

    monkeypatch.setattr(module, "OpenAI", Client)
    with pytest.raises(RuntimeError, match="truncated"):
        LLM("Qwen", "local").complete("Critique", {"prose": "An unfinished test."})
