"""Synthetic fixtures only; no manuscript or provider access."""

import pytest

from novel.narrative import (
    Beat,
    Draft,
    RepetitionKey,
    Review,
    approved_export,
    deduplicate_paragraphs,
    public_director_state,
    select_scene,
)


@pytest.fixture
def beats():
    return (
        Beat(
            "1",
            "dock",
            "Ada",
            "The last ferry leaves at dusk.",
            frozenset({"Ada", "Bo"}),
            True,
        ),
        Beat("2", "dock", "Bo", "I hid the fare.", frozenset({"Bo"})),
        Beat("3", "vault", "Cy", "The vault is empty.", frozenset({"Cy"}), True),
    )


def test_pov_does_not_mean_omniscient_public_access(beats):
    assert [b.event_id for b in select_scene(beats, "dock", "Ada")] == ["1"]
    assert select_scene(beats, "vault", "Ada") == ()
    assert select_scene(beats, "dock", "nobody") == ()


def test_director_is_public_and_bounded(beats):
    assert [b["event_id"] for b in public_director_state(beats)] == ["1", "3"]
    assert len(public_director_state(beats, 1)) == 1
    assert "fare" not in str(public_director_state(beats))
    with pytest.raises(ValueError):
        public_director_state(beats, 0)


def test_exact_normalized_duplicates_only():
    assert (
        deduplicate_paragraphs("Door shuts.\n\n door SHUTS. \n\nShe runs.")
        == "Door shuts.\n\nShe runs."
    )


def test_changed_circumstances_allow_repeated_request():
    key = RepetitionKey.create("Ada", "request", "Bo", "Pay now", "ferry-open")
    assert key == RepetitionKey.create(
        "Ada", "request", "Bo", " PAY now ", "ferry-open"
    )
    assert key != RepetitionKey.create(
        "Ada", "request", "Bo", "Pay now", "ferry-leaving"
    )


def test_approval_is_revision_specific(beats):
    sources = select_scene(beats, "dock", "Ada")
    draft = Draft.create("Ada", "The ferry bell rang.", sources)
    review = Review(
        draft.revision_id, "operator", True, "Synthetic test, not real approval"
    )
    assert approved_export(draft, review) == draft.prose
    revised = Draft.create("Ada", "The last bell rang.", sources, draft.revision_id)
    with pytest.raises(PermissionError):
        approved_export(revised, review)
    with pytest.raises(PermissionError):
        approved_export(draft, Review(draft.revision_id, "operator", False, "reject"))
    assert Draft.create("Ada", draft.prose, sources) == draft


def test_private_sources_rejected(beats):
    with pytest.raises(ValueError):
        Draft.create("Ada", "A secret.", beats)


class Provider:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.calls = []

    def complete(self, system, observation):
        self.calls.append((system, observation))
        return next(self.outputs)


def test_scene_pipeline_omits_mundane_and_hidden_events():
    from novel.engine.narrator import compose_scene, revise_scene

    events = [
        {
            "id": "1",
            "actor": "Ada",
            "location": "dock",
            "text": "The ferry leaves.",
            "witnesses": ["Ada", "Bo"],
            "public": True,
            "consequential": True,
        },
        {
            "id": "2",
            "actor": "Bo",
            "location": "dock",
            "text": "Hidden stolen fare.",
            "witnesses": ["Bo"],
            "public": False,
            "consequential": True,
        },
        {
            "id": "3",
            "actor": "Ada",
            "location": "dock",
            "text": "She waits.",
            "witnesses": ["Ada"],
            "public": True,
            "consequential": False,
        },
    ]
    provider = Provider(
        [
            "The ferry pulled away.\n\nThe ferry pulled away.",
            "Tighten the last sentence.",
            "Ada watched the ferry leave.",
        ]
    )
    scene = compose_scene(events, "Ada", "dock", provider)
    assert scene.draft.source_event_ids == ("1",)
    assert scene.draft.prose == "The ferry pulled away."
    assert "Hidden" not in str(provider.calls)
    assert "She waits" not in str(provider.calls)
    revised = revise_scene(scene, "Keep the focus on Ada.", provider)
    assert revised.draft.parent_id == scene.draft.revision_id
    assert revised.draft.revision_id != scene.draft.revision_id
    assert compose_scene(events[2:], "Ada", "dock", provider) is None


def test_prose_metrics_and_terminology():
    from novel.engine.chapter import evaluate_prose
    from novel.engine.narrator import prose_issues

    prose = "Investigation tick 3.\n\nDoor shuts.\n\nDoor shuts."
    report = evaluate_prose(prose)
    assert report["exact_duplicate_paragraphs"] == 1
    assert report["simulation_terms"] == 1
    assert "simulation terminology" in prose_issues(prose)


def test_blinded_attribution_has_no_answer_labels_in_samples():
    import json

    from novel.engine.chapter import blinded_attribution

    provider = Provider(['{"0":"unknown","1":"unknown"}'])
    report = blinded_attribution(
        [
            {"actor": "Ada", "text": "I will take the flooded stairs."},
            {"actor": "Bo", "text": "You first. I charge double for drowning."},
        ],
        provider,
    )
    payload = json.loads(provider.calls[0][1])
    assert set(payload["samples"][0]) == {"id", "dialogue"}
    assert report["accuracy"] == 0
    assert not report["human_approved"]


def test_requested_perspective_flags_narration_but_allows_first_person_dialogue():
    from novel.engine.narrator import perspective_issues

    assert (
        perspective_issues(
            "“I need the ticket,” Ada said. She reached for it.", "limited-third"
        )
        == ()
    )
    assert (
        perspective_issues('"My ticket," Ada said. She stepped back.', "objective")
        == ()
    )
    assert perspective_issues("I reach for the ticket.", "limited-third")
    assert perspective_issues("My fingers shake.", "objective")
    assert perspective_issues("I reach for the ticket.", "first-person") == ()
