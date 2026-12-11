"""Find what hand edits broke."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .config import Config
from .generate import BOSS_HURT, BOSS_KILL, geared, hit

TOLERANCE = 0.3

NEEDED = {
    "levels": ["level", "xp", "hp", "attack", "defense"],
    "monsters": ["name", "level", "hp", "attack", "defense", "xp", "gold", "drops"],
    "items": ["name", "kind", "level", "price", "sell"],
    "recipes": ["makes", "count", "needs"],
    "shops": ["name", "sells"],
    "skills": ["name", "tier", "cost", "power"],
}
NUMBERS = {"level", "xp", "hp", "attack", "defense", "gold", "price", "sell", "heals", "count", "tier", "cost", "power"}


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def check(data: dict[str, dict], cfg: Config) -> tuple[list[str], list[str]]:
    """(errors, warnings). `data` uses the built-in field names; messages use the user's."""
    def shown(kind: str, f: str) -> str:
        return cfg.fields.get(kind, {}).get(f, f)

    errors: list[str] = []
    for kind in ("levels", "monsters", "items", "recipes", "shops"):
        if kind not in data:
            errors.append(f"{kind}.json: missing")
    stats = NUMBERS | set(cfg.hero) | set(cfg.attributes)
    for kind, table in data.items():
        for i, r in table.items():
            at = f"{kind}.json: {i}"
            needs = [*NEEDED[kind], *(["slot", "rarity"] if kind == "items" and r.get("kind") == "gear" else [])]
            for f in needs:
                if f not in r:
                    errors.append(f"{at}: {shown(kind, f)} is missing")
            for f, v in r.items():
                if f in stats and not _is_number(v):
                    errors.append(f"{at}: {shown(kind, f)} is {v!r}, not a number")
                elif f in stats and v < 0:
                    errors.append(f"{at}: {shown(kind, f)} is {v}, below 0")
            errors += _shape(kind, at, r, shown)
    if errors:
        return errors, []       # the rest would only trip over the same problems

    items, recipes, shops, monsters = (data[k] for k in ("items", "recipes", "shops", "monsters"))

    def there(at: str, item: str) -> None:
        if item not in items:
            errors.append(f"{at}: no item {item!r} in items.json")

    for i, r in monsters.items():
        for d in r["drops"]:
            there(f"monsters.json: {i}: {shown('monsters', 'drops')}", d["item"])
    for i, r in recipes.items():
        there(f"recipes.json: {i}: {shown('recipes', 'makes')}", r["makes"])
        for n in r["needs"]:
            there(f"recipes.json: {i}: {shown('recipes', 'needs')}", n)
    for i, r in shops.items():
        for s in r["sells"]:
            there(f"shops.json: {i}: {shown('shops', 'sells')}", s)
    if errors:
        return errors, []

    errors += _levels(data["levels"], cfg) + _circles(recipes) + _money(items, recipes, shops)
    return errors, [*_unreachable(items, recipes, shops, monsters), *_gaps(monsters, cfg), *_feel(data, cfg, shown)]


def _shape(kind: str, at: str, r: dict, shown) -> list[str]:
    """Fields that hold lists or tables."""
    out = []
    if kind == "monsters" and "drops" in r:
        f = shown(kind, "drops")
        if not isinstance(r["drops"], list) or not all(isinstance(d, dict) for d in r["drops"]):
            return [f"{at}: {f} must be a list of drops"]
        for d in r["drops"]:
            if not isinstance(d.get("item"), str):
                out.append(f"{at}: {f}: a drop has no item")
                continue
            chance, lo, hi = d.get("chance"), d.get("min", 1), d.get("max", 1)
            if not _is_number(chance) or not 0 <= chance <= 1:
                out.append(f"{at}: {f}: {d['item']}: chance is {chance!r}, not between 0 and 1")
            if not _is_number(lo) or not _is_number(hi) or not 0 <= lo <= hi:
                out.append(f"{at}: {f}: {d['item']}: min {lo!r} and max {hi!r} do not make a range")
    if kind == "items":
        out += [f"{at}: {shown(kind, f)} must be text" for f in ("slot", "rarity") if f in r and not isinstance(r[f], str)]
    if kind == "recipes":
        if "makes" in r and not isinstance(r["makes"], str):
            out.append(f"{at}: {shown(kind, 'makes')} must be an item id")
        if "needs" in r:
            if not isinstance(r["needs"], dict):
                out.append(f"{at}: {shown(kind, 'needs')} must be items and counts")
            else:
                out += [f"{at}: {shown(kind, 'needs')}: {n} is {v!r}, not a count above 0"
                        for n, v in r["needs"].items() if not _is_number(v) or v <= 0]
    if kind == "shops" and "sells" in r:
        if not isinstance(r["sells"], list) or not all(isinstance(s, str) for s in r["sells"]):
            out.append(f"{at}: {shown(kind, 'sells')} must be a list of item ids")
    return out


def _circles(recipes: dict) -> list[str]:
    """Items that are, some recipes down, their own ingredient."""
    needs: dict[str, set] = {}
    for r in recipes.values():
        needs.setdefault(r["makes"], set()).update(r["needs"])
    out, reported = [], set()
    for start in needs:
        came = {start: None}
        queue = [start]
        while queue and start not in reported:
            at = queue.pop()
            for n in needs.get(at, ()):
                if n == start:
                    path = [start]
                    step = at
                    while step is not None:
                        path.insert(0, step)
                        step = came[step]
                    reported.update(path)
                    out.append(f"recipes.json: circle: {' <- '.join(path)}")
                    queue = []
                    break
                if n not in came:
                    came[n] = at
                    queue.append(n)
    return out


def _money(items: dict, recipes: dict, shops: dict) -> list[str]:
    """Things that can be bought, or made from what can be bought, and sold for more."""
    cost = {s: items[s]["price"] for shop in shops.values() for s in shop["sells"]}
    out = [f"items.json: {i}: bought for {c}, sold for {items[i]['sell']}" for i, c in cost.items()
           if items[i]["sell"] > c]
    for _ in range(len(recipes) + 1):       # as deep as recipes can nest
        moved = False
        for r in recipes.values():
            if r["count"] > 0 and all(n in cost for n in r["needs"]):
                each = sum(cost[n] * v for n, v in r["needs"].items()) / r["count"]
                if each < cost.get(r["makes"], math.inf):
                    cost[r["makes"]], moved = each, True
        if not moved:
            break
    for i, r in recipes.items():
        if all(n in cost for n in r["needs"]):
            spent, got = sum(cost[n] * v for n, v in r["needs"].items()), items[r["makes"]]["sell"] * r["count"]
            if got > spent:
                out.append(f"recipes.json: {i}: costs {round(spent, 2)} to make from shops, sells for {got}")
    return out


def _unreachable(items: dict, recipes: dict, shops: dict, monsters: dict) -> list[str]:
    have = {s for shop in shops.values() for s in shop["sells"]}
    have |= {d["item"] for m in monsters.values() for d in m["drops"] if d["chance"] > 0 and d.get("max", 1) > 0}
    while True:
        more = {r["makes"] for r in recipes.values() if r["count"] > 0 and have.issuperset(r["needs"])} - have
        if not more:
            return [f"items.json: {i}: no shop, drop or recipe gives it" for i in items if i not in have]
        have |= more


def _gaps(monsters: dict, cfg: Config) -> list[str]:
    near = max(3, math.ceil(cfg.max_level / 10))
    levels = {m["level"] for m in monsters.values()}
    empty = [n for n in range(1, cfg.max_level + 1) if not any(abs(n - m) <= near for m in levels)]
    return [f"monsters.json: no monster within {near} levels of level {run}" for run in _runs(empty)]


def _runs(numbers: list[int]) -> list[str]:
    """[1, 2, 3, 7] -> ["1 to 3", "7"]"""
    runs: list[list[int]] = []
    for n in numbers:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return [str(a) if a == b else f"{a} to {b}" for a, b in runs]


def _levels(levels: dict, cfg: Config) -> list[str]:
    out = []
    for cls in cfg.classes or [None]:
        have = {r["level"] for r in levels.values() if r.get("class") == cls}
        gone = [n for n in range(1, cfg.max_level + 1) if n not in have]
        if gone:
            out.append(f"levels.json: {f'{cls}: ' if cls else ''}level {', '.join(_runs(gone))} missing")
    return out


@dataclass
class Measure:
    """How one record plays. `low` and `high` are what `got` could be with half a point of rounding."""
    kind: str
    id: str
    field: str
    value: float
    label: str
    got: float
    low: float
    high: float
    want: float


def measure(data: dict, cfg: Config) -> list[Measure]:
    out = []

    def add(kind: str, i: str, f: str, value: float, label: str, got: float, want: float, *near: float) -> None:
        out.append(Measure(kind, i, f, value, label, got, min([got, *near]), max([got, *near]), want))

    # With classes there is no one hero in levels.json, so the plain one in rpg.toml stands in.
    heroes = {} if cfg.classes else {r["level"]: {**cfg.hero_at(1), **r} for r in data["levels"].values()}
    for i, m in data["monsters"].items():
        level, boss = m["level"], bool(m.get("boss"))
        hero = geared(heroes.get(level) or cfg.hero_at(level), level, data["items"], cfg)
        damage = max(hit(hero["attack"], m["defense"], cfg.damage), 1e-9)
        add("monsters", i, "hp", m["hp"], "hits to kill", m["hp"] / damage,
            cfg.feel["hits_to_kill"] * (BOSS_KILL if boss else 1), (m["hp"] - 0.5) / damage, (m["hp"] + 0.5) / damage)
        die, *near = (hero["hp"] / max(hit(m["attack"] + d, hero["defense"], cfg.damage), 1e-9) for d in (0, -0.5, 0.5))
        add("monsters", i, "attack", m["attack"], "hits to kill the hero", die,
            cfg.feel["hits_to_die"] / (BOSS_HURT if boss else 1), *near)

    plain = {m["level"]: m for m in data["monsters"].values() if not m.get("boss")}
    for i, r in data["levels"].items():
        m = plain.get(r["level"])
        if m and r["xp"] and m["xp"]:
            add("levels", i, "xp", r["xp"], "fights to level up", r["xp"] / m["xp"], cfg.feel["fights_per_level"])
    first = next(iter(cfg.rarities))
    for i, r in data["items"].items():
        m = plain.get(r["level"])
        if m and m["gold"] and r["kind"] == "gear" and r["rarity"] == first:
            add("items", i, "price", r["price"], "fights to buy", r["price"] / m["gold"], cfg.feel["fights_per_item"])
    return out


def _feel(data: dict, cfg: Config, shown) -> list[str]:
    return [f"{m.kind}.json: {m.id}: {shown(m.kind, m.field)} {m.value}: {m.got:.1f} {m.label}, rpg.toml asks for {m.want:.3g}"
            for m in measure(data, cfg) if m.low > m.want * (1 + TOLERANCE) or m.high < m.want * (1 - TOLERANCE)]
