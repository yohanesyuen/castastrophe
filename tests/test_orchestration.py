import pytest
from twisted.internet import defer

from novel.engine.actor import RepetitionDetector, identity_prefix
from novel.engine.simulation import Simulation
from novel.infra.database import Store
from novel.models import ActionProposal, CharacterSheet


class SnapshotWorld:
    """Contract stub, never used as a runtime world."""
    paused = False
    def __init__(self):
        self.human = set()
        self.generations = {'a': 0, 'b': 0}
        self.executed = []
        self.elapsed = 0
    def actor_ids(self): return ['a', 'b']
    def observe(self, actor_id): return {'actor': actor_id, 'room': 'dock'}
    def is_human(self, actor_id): return actor_id in self.human
    def generation(self, actor_id): return self.generations[actor_id]
    def pending_events(self): return []
    def public_state(self): return {}
    def acknowledge(self, event_id): pass
    def execute(self, actor_id, proposal, expected_generation=None):
        self.executed.append(actor_id)
        return {'accepted': True}
    def advance(self, seconds=60):
        self.elapsed += seconds
        return []


class Provider:
    def complete(self, prefix, payload):
        return '{"kind":"wait"}'


def sheets():
    return [CharacterSheet(id=a, name=a, history='A different past', secrets=[a+' secret']) for a in ['a','b']]


def test_parallel_snapshot_inference_and_takeover(monkeypatch,tmp_path):
    pending=[]
    def worker(function,*args):
        d=defer.Deferred()
        pending.append((d,function,args))
        return d
    monkeypatch.setattr('novel.engine.simulation.threads.deferToThread',worker)
    world=SnapshotWorld()
    store=Store(tmp_path/'story.sqlite3')
    sim=Simulation(world,store,Provider(),sheets())
    result=sim.step()
    assert len(pending)==2 and not world.executed
    assert sim.step().called  # overlap is refused
    world.human.add('a'); world.generations['a']+=1
    for d,fn,args in reversed(pending): d.callback(fn(*args))
    outcomes=[]; result.addCallback(outcomes.extend)
    assert world.executed==['b']
    assert outcomes[0]['reason']=='control_changed'
    assert world.elapsed==60 and not sim.busy
    assert 'b secret' not in pending[0][2][1].model_dump_json()
    store.close()


def test_failed_actor_does_not_discard_other_proposal(monkeypatch,tmp_path):
    pending=[]
    def worker(*args):
        d=defer.Deferred();pending.append(d);return d
    monkeypatch.setattr('novel.engine.simulation.threads.deferToThread',worker)
    world=SnapshotWorld();store=Store(tmp_path/'story.sqlite3')
    sim=Simulation(world,store,Provider(),sheets())
    sim.step()
    pending[0].errback(ValueError('malformed provider result'))
    pending[1].callback((ActionProposal(kind='wait'), None))
    assert world.executed==['b'] and not sim.busy
    store.close()


def test_repetition_and_changed_circumstances():
    detector=RepetitionDetector()
    proposal=ActionProposal(kind='request',target='b',content='Please preserve the logs')
    assert not detector.observe('a',proposal,{'room':'dock','time':0})
    assert detector.observe('a',ActionProposal(kind='request',target='b',content='retain records'),{'room':'dock','time':5})
    assert not detector.observe('a',proposal,{'room':'dock','new_fact':'records burned'})
    assert not detector.observe('b',proposal,{'room':'dock'})


def test_stable_prefix_and_strict_actions():
    sheet=sheets()[0]
    assert identity_prefix(sheet)==identity_prefix(sheet)
    assert 'b secret' not in identity_prefix(sheet)
    with pytest.raises(ValueError): ActionProposal(kind='teleport')
    with pytest.raises(ValueError): ActionProposal(kind='wait',hidden_knowledge='secret')


def test_snapshot_failure_does_not_stick_busy(tmp_path):
    world=SnapshotWorld();store=Store(tmp_path/'story.sqlite3')
    sim=Simulation(world,store,Provider(),sheets())
    def broken(actor): raise ValueError('observation unavailable')
    world.observe=broken
    with pytest.raises(ValueError): sim.step()
    assert not sim.busy
    store.close()
