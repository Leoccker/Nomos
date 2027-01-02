"""Norms of the public corpus, read from the manifests: adding a law is adding a manifest."""

from dataclasses import dataclass
from datetime import date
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
    # What its items are called: "Art.", or "Súmula Vinculante" (STF) or "Súmula" (STJ).
    unit: str = "Art."
    # An amendment's own article that says, until a date, how an article it changed applies. The notice, checked by
    # a person against that article, goes into answers that quote the changed passage without the limit in_force.
    transition: dict | None = None


def article_label(norm: Norm, ref: str) -> str:
    """"CC, Art. 1.240-A" or "STF, Súmula Vinculante 11": the way the source writes it, and the header of its chunks."""
    number, *suffix = ref.split("-")
    return f"{norm.label}, {norm.unit} {'-'.join((f'{int(number):,}'.replace(',', '.'), *suffix))}"


def manifest_paths(data: Path = DATA) -> list[Path]:
    """The Constitution first, then the other laws in alphabetical order."""
    return sorted((data / "manifests").glob("*.json"), key=lambda path: (path.stem != "constitution", path.stem))


@lru_cache(maxsize=1)
def norms() -> dict[str, Norm]:
    return {key: Norm(key, spec["label"], spec["title"], spec["name"], spec["norm_urn"], tuple(spec["aliases"]),
                      spec.get("unit", "Art."), spec.get("transition"))
            for path in manifest_paths()
            for key, spec in json.loads(path.read_text(encoding="utf-8"))["norms"].items()}


def by_hand(path: Path) -> bool:
    """The súmulas are updated by a person, in the repository (see the README): the STF refuses automated access."""
    return json.loads(path.read_text(encoding="utf-8")).get("kind") == "sumulas"


def transition_rule(key: str | None, ref: str | None, as_of: date | None = None) -> tuple[Norm, str] | None:
    """The rule in force for an article whose consolidated text only fully applies later (CF art. 7 and EC 141)."""
    day = (as_of or date.today()).isoformat()
    return next(((norm, rule["rule"]) for norm in norms().values() if (rule := norm.transition)
                 and (rule["norm"], rule["article_ref"]) == (key, ref) and rule["since"] <= day < rule["until"]), None)


def norm_of(urn: str) -> Norm:
    return next(norm for norm in norms().values() if norm.urn == urn)


def urns() -> list[str]:
    return [norm.urn for norm in norms().values()]
