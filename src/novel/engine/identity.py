"""One-time constrained identity elaboration, persisted before play."""
import json

from novel.engine.actor import Provider
from novel.models import CharacterSheet


def elaborate(provider: Provider, seed: CharacterSheet, constraints: str) -> CharacterSheet:
    answer = provider.complete(
        'Elaborate this fictional identity within scenario constraints. Keep id and name unchanged. '
        'Do not add world facts, powers or privileged knowledge. Return full CharacterSheet JSON. '
        'Express personality through contradictory needs and choices; avoid stereotypes. Schema: '
        + json.dumps(CharacterSheet.model_json_schema()),
        json.dumps({'seed': seed.model_dump(), 'constraints': constraints}))
    sheet = CharacterSheet.model_validate_json(answer)
    if (sheet.id, sheet.name) != (seed.id, seed.name):
        raise ValueError('identity elaboration changed actor identity')
    # Elaborations cannot acquire secrets or new canonical knowledge.
    return sheet.model_copy(update={'private_knowledge': seed.private_knowledge,
                                    'secrets': seed.secrets,
                                    'misconceptions': seed.misconceptions})
