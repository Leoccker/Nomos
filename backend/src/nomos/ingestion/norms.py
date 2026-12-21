"""Norms of the public corpus, read from the manifests: adding a law is adding a manifest."""

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

DATA = Path("/app/data") if Path("/app/data").exists() else Path(__file__).resolve().parents[3] / "data"


@dataclass(frozen=True)
class Norm:
    key: str
    label: str
    title: str
    name: str
    urn: str
    aliases: tuple[str, ...]


def manifest_paths(data: Path = DATA) -> list[Path]:
    """The Constitution first, then the other laws in alphabetical order."""
    return sorted((data / "manifests").glob("*.json"), key=lambda path: (path.stem != "constitution", path.stem))


@lru_cache(maxsize=1)
def norms() -> dict[str, Norm]:
    return {key: Norm(key, spec["label"], spec["title"], spec["name"], spec["norm_urn"], tuple(spec["aliases"]))
            for path in manifest_paths()
            for key, spec in json.loads(path.read_text(encoding="utf-8"))["norms"].items()}


def norm_of(urn: str) -> Norm:
    return next(norm for norm in norms().values() if norm.urn == urn)


def urns() -> list[str]:
    return [norm.urn for norm in norms().values()]
