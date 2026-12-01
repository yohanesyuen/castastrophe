"""Read a retired bootstrap database without changing it; archive witnessed events."""
import argparse
import json
import sqlite3
from pathlib import Path

from novel.infra.database import Store


def import_events(source: Path, destination: Path, source_id: str) -> int:
    with sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True) as old:
        old.row_factory = sqlite3.Row
        actors = [r[0] for r in old.execute('SELECT id FROM characters')]
        rows = list(old.execute('SELECT * FROM events ORDER BY id'))
    store = Store(destination)
    try:
        for row in rows:
            kind = row['action']
            columns = set(row.keys())
            if 'witnesses' in columns:
                witnesses = json.loads(row['witnesses'])
            elif kind == 'speak':
                witnesses = actors
            else:
                witnesses = [row['actor']]
                if kind == 'whisper' and row['target']:
                    witnesses.append(row['target'])
            store.append_event({'event_id': f'legacy:{source_id}:{row["id"]}',
                'actor': row['actor'], 'kind': kind, 'text': row['content'],
                'witnesses': witnesses, 'public': kind in {'speak', 'share'},
                'consequential': kind in {'inspect', 'share'},
                'world_revision': 0, 'location': 'legacy-archive',
                'legacy_chapter': row['chapter'], 'legacy_source': source_id})
        return len(rows)
    finally:
        store.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--source-id', required=True, help='Stable unique archive label, reused on reruns')
    args = parser.parse_args()
    print(f'Archived {import_events(args.source, args.destination, args.source_id)} events')
