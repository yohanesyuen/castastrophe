import importlib.util
import json
import sqlite3
from pathlib import Path

from novel.cli import main
from novel.engine.narrator import compose_scene, interpret_beats
from novel.infra.database import Store


def event(event_id='1', **kwargs):
    return {'id':event_id,'actor':'mei','kind':'move','text':'Mei reached the shed.',
            'witnesses':['mei'],'public':True,'consequential':True,
            'world_revision':1,'location':'shed',**kwargs}


class Scripted:
    def __init__(self,*answers): self.answers=iter(answers);self.inputs=[]
    def complete(self,prefix,payload):
        self.inputs.append(payload)
        return next(self.answers)


def test_human_editorial_cli_round_trip(tmp_path,monkeypatch,capsys):
    path=tmp_path/'story.sqlite3'
    store=Store(path);store.append_event(event());store.close()
    llm=Scripted('{"beats":[]}', 'Mei reached the shed.', 'Tighten the opening.',
                 'At last, Mei reached the shed.')
    monkeypatch.setattr('novel.cli.provider',lambda args: llm)
    args=['--metadata',str(path)]
    main(args+['draft','opening','--pov','mei','--location','shed'])
    store=Store(path)
    drafts=store.drafts('opening')
    assert len(drafts)==2 and len(store.scene_metadata('opening'))==2
    try: store.approved('opening');assert False
    except PermissionError: pass
    revision=drafts[-1].revision_id;store.close()
    main(args+['review','opening','approve','--revision',revision,'--reviewer','Synthetic test author'])
    out=tmp_path/'approved.md'
    main(args+['export','opening','--output',str(out)])
    assert out.read_text().strip()=='At last, Mei reached the shed.'
    assert 'awaiting human review' in capsys.readouterr().out


def test_global_stakes_and_interpreted_relationships_are_witness_scoped():
    events=[event(kind='pressure',location=None,text='The ferry leaves.'),
            event('2',kind='speak',consequential=False,text='I forgive you.'),
            event('secret',kind='think',witnesses=['rafi'],public=False,text='private secret')]
    classifier=Scripted('{"beats":[{"event_id":"2","category":"relationship"},{"event_id":"secret","category":"revelation"},{"event_id":"invented","category":"victory"}]}')
    beats=interpret_beats(events,'mei','shed',classifier)
    assert [b.event_id for b in beats]==['1','2']
    assert beats[-1].category=='relationship'
    assert 'private secret' not in classifier.inputs[0]
    writer=Scripted('The last ferry left.', 'Keep it.')
    assert compose_scene(events,'mei','shed',writer).draft.source_event_ids==('1',)


def test_import_legacy_events_readonly_and_idempotent(tmp_path):
    module_path=Path(__file__).parents[1]/'scripts/import_legacy_events.py'
    spec=importlib.util.spec_from_file_location('importer',module_path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    source=tmp_path/'old.sqlite3'
    with sqlite3.connect(source) as old:
        old.executescript('CREATE TABLE characters(id TEXT); CREATE TABLE events(id INTEGER,chapter INTEGER,actor TEXT,action TEXT,target TEXT,content TEXT,witnesses TEXT);')
        old.execute('INSERT INTO characters VALUES (?)',('mei',))
        old.execute('INSERT INTO events VALUES(1,1,?,?,?,?,?)',('mei','think',None,'private',json.dumps(['mei'])))
    original=source.read_bytes();destination=tmp_path/'story.sqlite3'
    assert module.import_events(source,destination,'old')==1
    module.import_events(source,destination,'old')
    store=Store(destination)
    assert len(store.events())==1 and not store.events(actor='rafi')
    store.close()
    assert source.read_bytes()==original


def test_actual_published_chapter_repeated_suffix_and_tick_leak():
    from novel.engine.narrator import prose_issues
    from novel.narrative import deduplicate_paragraphs
    fixture = Path(__file__).parent / 'fixtures/published_ch1_repetition.txt'
    source = fixture.read_text()
    clean = deduplicate_paragraphs(source)
    assert clean.count('Adrian left the notice open.') == 1
    assert 'simulation terminology' in prose_issues(clean)
