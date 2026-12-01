"""Atomic exports keep autonomous drafts distinct from approved manuscripts."""
import os
import tempfile
from pathlib import Path

from novel.infra.database import Store


def atomic_text(path: str | Path, text: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return path


def export_approved(store: Store, scene: str, path: str | Path) -> Path:
    return atomic_text(path, store.approved(scene).prose + "\n")
