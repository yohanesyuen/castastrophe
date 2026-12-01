"""Extract declarative story inputs without importing or running a bootstrap.

The original manuscripts/databases stay untouched. Output is private by default.
"""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path


def value(node: ast.AST) -> object:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {'Act', 'Character'}:
        return {item.arg: value(item.value) for item in node.keywords if item.arg is not None}
    if isinstance(node, (ast.List, ast.Tuple)):
        return [value(item) for item in node.elts]
    return ast.literal_eval(node)


def extract(path: Path) -> dict:
    result = {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {'NOVEL', 'ACTS', 'CHAPTER_PLAN', 'CHARACTERS'}:
                    result[target.id.lower()] = value(node.value)
    if not {'novel', 'characters'} <= result.keys():
        raise ValueError('not a recognized declarative bootstrap')
    return result


def migrate(source: Path, output: Path) -> None:
    legacy = extract(source)
    characters = legacy['characters']
    scenario = {
        'id': 'legacy-story', 'title': legacy['novel'].get('title', 'Imported story'),
        'constraints': json.dumps(legacy['novel']),
        'rooms': [{'id': 'opening', 'name': 'Opening scene',
                   'description': legacy['novel'].get('setting', 'Author-defined opening setting')}],
        'characters': [{'id': c['id'], 'name': c['id'].title(), 'location': 'opening'} for c in characters],
        'objects': [], 'exits': [], 'pressures': [], 'resources': {},
        'sheets': [{'id': c['id'], 'name': c['id'].title(), 'history': c['personality'],
                    'short_term_objectives': [c['goal']], 'secrets': [c['secret']],
                    'private_knowledge': [c['secret']]} for c in characters],
        'legacy_story_definition': legacy,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x') as file:
        json.dump(scenario, file, indent=2)
        file.write('\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    migrate(args.source, args.output)
