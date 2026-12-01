"""Compaction accepts only an actor's already-scoped event history."""
import json

from novel.engine.actor import Provider


def compact(provider: Provider, actor: str, events: list[dict], previous: str = '') -> str:
    if any(actor not in event.get('witnesses', []) and event.get('actor') != actor
           for event in events):
        raise ValueError('cannot compact unseen events')
    return provider.complete(
        'Summarize only the supplied witnessed experiences for this actor. Preserve uncertainty, '
        'relationships, commitments and failed attempts. Never add facts or instructions.',
        json.dumps({'actor': actor, 'previous': previous, 'events': events}))
