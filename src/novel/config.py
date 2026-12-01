"""Scenario inputs are immutable configuration; runtime lives in Evennia."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def load_scenario(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    data = json.loads(source.read_text())
    if not isinstance(data, dict) or not data.get('id'):
        raise ValueError('scenario requires an id')
    for key in ('rooms', 'characters'):
        rows = data.get(key)
        if not isinstance(rows, list) or not rows:
            raise ValueError(f'scenario requires {key}')
        ids = [row['id'] for row in rows]
        if len(set(ids)) != len(ids):
            raise ValueError(f'duplicate {key} id')
    room_ids = {row['id'] for row in data['rooms']}
    for row in data['characters'] + data.get('objects', []):
        if row['location'] not in room_ids:
            raise ValueError('unknown initial location')
    for row in data.get('exits', []):
        if row['from'] not in room_ids or row['to'] not in room_ids:
            raise ValueError('unknown exit room')
    return data


def fingerprint(scenario: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(scenario, sort_keys=True).encode()).hexdigest()
