"""Persistent timer; inference remains outside the reactor thread."""
from evennia.scripts.scripts import DefaultScript
from twisted.internet.defer import maybeDeferred


class SimulationClock(DefaultScript):
    def at_script_creation(self):
        self.key = "fiction-simulation-clock"
        self.interval = 5
        self.start_delay = True
        self.persistent = True

    def at_repeat(self):
        if self.ndb.inflight or not self.obj:
            return
        service = self.obj.ndb.simulation
        if service is None or service.world.paused:
            return
        self.ndb.inflight = True
        pending = maybeDeferred(service.step)

        def finished(result):
            self.ndb.inflight = False
            return result

        pending.addBoth(finished)
        return pending
