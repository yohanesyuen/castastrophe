"""Local world setup and human editorial controls."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from novel.infra.database import Store
from novel.infra.export import atomic_text
from novel.infra.llm import LLM


def provider(args: argparse.Namespace) -> LLM:
    return LLM(model=args.model, provider=args.provider, base_url=args.base_url)


def init_game(path: Path, scenario: Path) -> None:
    path = path.resolve()
    if path.exists():
        raise ValueError('game directory already exists')
    path.parent.mkdir(parents=True, exist_ok=True)
    executable = Path(sys.executable).with_name('evennia')
    subprocess.run([str(executable), '--init', path.name], cwd=path.parent, check=True)
    settings = path / 'server/conf/settings.py'
    settings.write_text(settings.read_text() + '\n# Castastrophe integration\n'
        "BASE_CHARACTER_TYPECLASS = 'novel.world.typeclasses.ActorCharacter'\n"
        "CMDSET_CHARACTER = 'novel.world.commands.CharacterCmdSet'\n"
        "CMDSET_ACCOUNT = 'novel.world.commands.AccountCmdSet'\n"
        "AT_SERVER_STARTSTOP_MODULE = 'novel.world.service'\n"
        f'NOVEL_SCENARIO = {str(scenario.resolve())!r}\n'
        f'NOVEL_METADATA = {str(path / "story.sqlite3")!r}\n'
        'NOVEL_AUTOSTART = False\n'
        "TELNET_INTERFACES = ['127.0.0.1']\n"
        "WEBSERVER_INTERFACES = ['127.0.0.1']\n"
        "WEBSOCKET_CLIENT_INTERFACE = '127.0.0.1'\n")
    print(f'Created {path}. Next: cd {path} && evennia migrate && evennia createsuperuser && evennia start')


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog='castastrophe', description='Autonomous characters; humans keep the editorial keys.')
    p.add_argument('--metadata', default='runtime/story.sqlite3')
    p.add_argument('--provider', choices=['responses', 'local'], default=os.getenv('NOVEL_PROVIDER', 'responses'))
    p.add_argument('--model', default=os.getenv('NOVEL_MODEL', 'gpt-5.6-luna'))
    p.add_argument('--base-url', default=os.getenv('NOVEL_BASE_URL'))
    sub = p.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init-game')
    init.add_argument('path', type=Path)
    init.add_argument('--scenario', type=Path, required=True)
    events = sub.add_parser('events')
    events.add_argument('--actor')
    events.add_argument('--limit', type=int, default=30)
    generate = sub.add_parser('generate-identity')
    generate.add_argument('scenario', type=Path)
    generate.add_argument('actor')
    identity = sub.add_parser('identity')
    identity.add_argument('actor')
    draft = sub.add_parser('draft')
    draft.add_argument('scene')
    draft.add_argument('--pov', required=True)
    draft.add_argument('--location', required=True)
    draft.add_argument('--perspective', choices=['limited-third', 'first-person', 'objective'], default='limited-third')
    inspect = sub.add_parser('inspect')
    inspect.add_argument('scene')
    revise = sub.add_parser('revise')
    revise.add_argument('scene')
    revise.add_argument('--notes', required=True)
    review = sub.add_parser('review')
    review.add_argument('scene')
    review.add_argument('decision', choices=['approve', 'reject', 'revise'])
    review.add_argument('--revision', required=True)
    review.add_argument('--reviewer', required=True)
    review.add_argument('--note', default='')
    export = sub.add_parser('export')
    export.add_argument('scenes', nargs='+')
    export.add_argument('--output', type=Path, required=True)
    evaluate = sub.add_parser('evaluate')
    evaluate.add_argument('file', type=Path)
    return p


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    if args.command == 'init-game':
        init_game(args.path, args.scenario)
        return
    if args.command == 'evaluate':
        from novel.engine.chapter import evaluate_prose
        print(json.dumps(evaluate_prose(args.file.read_text()), indent=2))
        return
    store = Store(args.metadata)
    try:
        if args.command == 'events':
            print(json.dumps(store.events(actor=args.actor, limit=args.limit), indent=2))
        elif args.command == 'generate-identity':
            from novel.config import load_scenario
            from novel.engine.identity import elaborate
            from novel.models import CharacterSheet
            scenario = load_scenario(args.scenario)
            seed = next((s for s in scenario.get('sheets', []) if s['id'] == args.actor), None)
            if seed is None:
                raise ValueError('unknown scenario actor')
            if store.identity(args.actor) is not None:
                raise ValueError('identity is already persisted; it will not be regenerated')
            sheet = elaborate(provider(args), CharacterSheet.model_validate(seed), scenario.get('constraints', ''))
            store.save_identity(args.actor, sheet.model_dump())
            print(f'Persisted identity for {args.actor}')
        elif args.command == 'identity':
            print(json.dumps({'identity': store.identity(args.actor), 'memory': store.memory(args.actor)}, indent=2))
        elif args.command == 'inspect':
            print(json.dumps({'revisions': [asdict(d) for d in store.drafts(args.scene)],
                              'reviews': store.reviews(args.scene), 'metadata': store.scene_metadata(args.scene)}, indent=2))
        elif args.command == 'review':
            store.review(args.scene, args.revision, args.decision, args.reviewer, args.note)
        elif args.command == 'export':
            prose = '\n\n'.join(store.approved(scene).prose for scene in args.scenes)
            atomic_text(args.output, prose + '\n')
            print(f'Exported {len(args.scenes)} approved scenes to {args.output}')
        elif args.command == 'draft':
            from novel.engine.narrator import compose_scene, revise_scene
            scene = compose_scene(store.events(), args.pov, args.location, provider(args), args.perspective, interpret_dialogue=True)
            if scene is None:
                print('No consequential witnessed beats; no prose generated.')
                return
            store.save_draft(args.scene, scene.draft)
            store.save_scene_metadata(args.scene, scene.draft.revision_id, {
                'critique': scene.critique, 'notes': '', 'perspective': scene.perspective,
                'issues': list(scene.issues), 'source_event_ids': list(scene.draft.source_event_ids)})
            revised = revise_scene(scene, scene.critique, provider(args))
            store.save_draft(args.scene, revised.draft)
            store.save_scene_metadata(args.scene, revised.draft.revision_id, {
                'critique': revised.critique, 'notes': scene.critique, 'perspective': revised.perspective,
                'issues': list(revised.issues), 'source_event_ids': list(revised.draft.source_event_ids)})
            print(json.dumps({'revision': revised.draft.revision_id, 'prose': revised.draft.prose,
                              'critique': scene.critique, 'issues': revised.issues,
                              'status': 'awaiting human review'}, indent=2))
        elif args.command == 'revise':
            from novel.engine.narrator import SceneDraft, extract_beats, revise_scene
            drafts = store.drafts(args.scene)
            if not drafts:
                raise ValueError('no scene draft')
            draft = drafts[-1]
            sources = [e for e in store.events(actor=draft.pov) if e['id'] in draft.source_event_ids]
            metadata = store.scene_metadata(args.scene)
            perspective = next((m['perspective'] for m in metadata if m['revision_id'] == draft.revision_id), 'limited-third')
            revised = revise_scene(SceneDraft(draft, extract_beats(sources), '', perspective, ()), args.notes, provider(args))
            store.save_draft(args.scene, revised.draft)
            store.save_scene_metadata(args.scene, revised.draft.revision_id, {
                'critique': revised.critique, 'notes': args.notes, 'perspective': revised.perspective,
                'issues': list(revised.issues), 'source_event_ids': list(revised.draft.source_event_ids)})
            print(json.dumps(asdict(revised.draft), indent=2))
    finally:
        store.close()
