import importlib.util
from pathlib import Path


def test_declarative_migration_never_executes_source(tmp_path):
    path=Path(__file__).parents[1]/'scripts/migrate_legacy_story.py'
    spec=importlib.util.spec_from_file_location('migration',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    source=tmp_path/'legacy.py'
    source.write_text("raise RuntimeError('do not execute')\nNOVEL={'title':'A','setting':'Dock'}\nCHARACTERS=[Character(id='a',personality='Careful',goal='Escape',secret='Debt')]\n")
    output=tmp_path/'scenario.json'
    module.migrate(source,output)
    import json
    result=json.loads(output.read_text())
    assert result['sheets'][0]['secrets']==['Debt']
    assert result['legacy_story_definition']['novel']['title']=='A'
