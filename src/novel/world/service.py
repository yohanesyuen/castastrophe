"""Evennia startup hook and standalone simulation composition."""
import os

from django.conf import settings


def startup(scenario_path, metadata_path, provider=None, model=None, base_url=None):
    from novel.config import load_scenario
    from novel.engine.simulation import Simulation
    from novel.infra.database import Store
    from novel.infra.llm import LLM
    from novel.models import CharacterSheet

    from .setup import setup_world

    scenario = load_scenario(scenario_path)
    world = setup_world(scenario)
    sheets = [CharacterSheet.model_validate(value) for value in scenario.get("sheets", [])]
    llm = LLM(provider=provider or "responses", model=model or "gpt-5.6-luna", base_url=base_url)
    simulation = Simulation(world, Store(metadata_path), llm, sheets)
    world.root.ndb.simulation = simulation
    return simulation


def at_server_start():
    path = getattr(settings, "NOVEL_SCENARIO", None)
    if not path:
        return
    simulation = startup(path, getattr(settings, "NOVEL_METADATA", "narrative.sqlite3"),
                         getattr(settings, "NOVEL_PROVIDER", os.getenv("NOVEL_PROVIDER", "responses")),
                         getattr(settings, "NOVEL_MODEL", os.getenv("NOVEL_MODEL", "gpt-5.6-luna")),
                         getattr(settings, "NOVEL_BASE_URL", os.getenv("NOVEL_BASE_URL")))
    world = simulation.world
    world.paused = not getattr(settings, "NOVEL_AUTOSTART", False)
    if not world.root.scripts.get("fiction-simulation-clock"):
        world.root.scripts.add("novel.world.scripts.SimulationClock")


def at_server_stop():
    from evennia.objects.models import ObjectDB

    from .adapter import TAG_CATEGORY

    for root in ObjectDB.objects.get_by_tag(category=TAG_CATEGORY):
        simulation = root.ndb.simulation
        if simulation is None:
            continue
        simulation.pause()
        for actor in simulation.world.actor_ids():
            simulation.world.control(actor, simulation.world.is_human(actor))
        simulation.flush_events()
        simulation.store.close()
        root.ndb.simulation = None
