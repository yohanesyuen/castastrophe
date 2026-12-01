"""Tests for narrative director diagnose API."""

from novel.engine.director import diagnose


def test_private_event_exclusion():
    events = [
        {"event_id": "e1", "public": True, "consequential": True},
        {"event_id": "e2", "public": False, "consequential": True},
    ]
    # Even though e2 is consequential, it's private so it should be excluded.
    # If e1 is the only public event, with 1 event, stagnation check or normal progress applies.
    res = diagnose(
        events=events, objectives=[], requests=[], delayed_events=[], interventions=[]
    )
    assert res["cause"] == "meaningful_progress"
    assert "e2" not in res["evidence_event_ids"]


def test_disallowed_intervention_refused():
    events = [
        {"event_id": "e1", "public": True, "consequential": False},
        {"event_id": "e2", "public": True, "consequential": False},
        {"event_id": "e3", "public": True, "consequential": False},
        {"event_id": "e4", "public": True, "consequential": False},
    ]
    delayed_events = [{"id": "d1"}]
    interventions = [{"id": "int-1", "type": "character_choice_override"}]
    res = diagnose(
        events=events,
        objectives=[],
        requests=[],
        delayed_events=delayed_events,
        interventions=interventions,
    )
    assert res["eligible"] is False
    assert res["intervention_id"] is None
    assert res["cause"] == "disallowed_intervention_refused"


def test_meaningful_progress_no_intervention():
    events = [
        {"event_id": "e1", "public": True, "consequential": True},
        {"event_id": "e2", "public": True, "consequential": False},
        {"event_id": "e3", "public": True, "consequential": True},
        {"event_id": "e4", "public": True, "consequential": True},
    ]
    interventions = [{"id": "int-env", "type": "environmental"}]
    res = diagnose(
        events=events,
        objectives=[],
        requests=[],
        delayed_events=[],
        interventions=interventions,
    )
    assert res["cause"] == "meaningful_progress"
    assert res["eligible"] is False
    assert res["intervention_id"] is None


def test_stagnation_detection():
    events = [
        {"event_id": "e1", "public": True, "consequential": False},
        {"event_id": "e2", "public": True, "consequential": False},
        {"event_id": "e3", "public": True, "consequential": False},
        {"event_id": "e4", "public": True, "consequential": False},
    ]
    interventions = [{"id": "int-deadline", "type": "deadline", "eligible": True}]
    res = diagnose(
        events=events,
        objectives=[],
        requests=[],
        delayed_events=[],
        interventions=interventions,
    )
    assert res["cause"] == "repetition"
    assert res["eligible"] is True
    assert res["intervention_id"] == "int-deadline"


def test_ineligible_scenario_event_is_not_selected():
    events = [
        {"id": str(i), "public": True, "consequential": False, "text": str(i)}
        for i in range(4)
    ]
    result = diagnose(
        events,
        [],
        [],
        [],
        [{"id": "storm", "type": "environmental", "eligible": False}],
    )
    assert result["intervention_id"] is None


def test_private_objectives_requests_and_delays_are_not_observed():
    events = [
        {"id": str(i), "public": True, "consequential": False, "text": str(i)}
        for i in range(4)
    ]
    result = diagnose(
        events,
        [{"description": "secret", "public": False}],
        [{"status": "pending", "public": False}],
        [{"public": False}],
        [],
    )
    assert result["active_objectives"] == []
    assert result["cause"] == "stagnation"


def test_supervisory_model_sees_only_public_snapshot_and_cannot_invent_event():
    from novel.engine.director import supervise

    class DirectorProvider:
        def complete(self, system, observation):
            assert "hidden-secret" not in observation
            return '{"cause":"bored","intervention_id":"manufactured-victory"}'

    events = [
        {"id": str(i), "public": True, "consequential": False, "text": str(i)}
        for i in range(4)
    ]
    events.append({"public": False, "text": "hidden-secret"})
    result = supervise(
        events,
        [{"description": "hidden-secret", "public": False}],
        [],
        [],
        [{"id": "rain", "type": "environmental", "eligible": True}],
        DirectorProvider(),
    )
    assert result["intervention_id"] is None
    assert not result["eligible"]
