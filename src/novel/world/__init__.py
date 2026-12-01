"""Evennia integration, loaded lazily after Django initialization."""
__all__ = ["EvenniaWorld", "setup_world"]


def __getattr__(name):
    if name == "EvenniaWorld":
        from .adapter import EvenniaWorld
        return EvenniaWorld
    if name == "setup_world":
        from .setup import setup_world
        return setup_world
    raise AttributeError(name)
