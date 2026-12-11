"""Settings -> data. Records are dicts by id, under the built-in field names."""
from __future__ import annotations

import random

from .config import Config, ConfigError, slug

VARY = 0.15             # how far one monster strays from [feel]
BOSS_KILL, BOSS_HURT, BOSS_LOOT = 3, 1.5, 5
GEAR_SHARE = 0.5        # a basic piece of gear adds this share of the hero's own stat


def bands(max_level: int, n: int) -> list[tuple[int, int]]:
    """The levels of each region, wider towards the end."""
    edges = [0]
    for i in range(1, n + 1):
        edges.append(max(round(max_level * (i / n) ** 1.25), edges[-1] + 1))
    return [(a + 1, b) for a, b in zip(edges, edges[1:])]


def spot(j: int) -> float:
    """Where monster j stands in its region's levels: 0, 1/2, 3/4, 1/4... Adding one moves none of the others."""
    v, half = 0.0, 0.5
    while j:
        v += half * (j & 1)
        j >>= 1
        half /= 2
    return (1 - v) % 1


def hit(attack: float, defense: float, rule: str) -> float:
    return max(1, attack - defense) if rule == "subtract" else attack * 100 / (100 + defense)


def attack_for(damage: float, defense: float, rule: str) -> float:
    return damage + defense if rule == "subtract" else damage * (100 + defense) / 100


def xp_at(level: int) -> int:
    return 30 + 5 * (level - 1)


def gold_at(level: int) -> int:
    return 5 + 2 * (level - 1)


def geared(hero: dict, level: int, items: dict, cfg: Config) -> dict:
    """The hero's stats with the best first-rarity gear of their level in every slot."""
    out, first = dict(hero), next(iter(cfg.rarities))
    for slot, stat in cfg.slots.items():
        out[stat] += max((it.get(stat, 0) for it in items.values()
                          if it.get("slot") == slot and it.get("rarity") == first and it["level"] <= level), default=0)
    return out


def _num(v: float):
    v = round(v, 2)
    return int(v) if v == int(v) else v


def _title(text: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in text.replace("_", " ").split())


def _pick(cfg: Config, kind: str, region: str, n: int) -> list[str]:
    """n words for a region; asking for more keeps the first ones."""
    words = list(cfg.words[kind])
    random.Random(f"{cfg.seed}/{region}/{kind}").shuffle(words)
    return [words[i % len(words)] + (f" {i // len(words) + 1}" if i >= len(words) else "") for i in range(n)]


def _add(table: dict, key: str, record: dict) -> None:
    if key in table:
        raise ConfigError(f"two records would both be called {key!r}; change a name in rpg.toml")
    table[key] = record


def generate(cfg: Config) -> dict[str, dict]:
    data: dict[str, dict] = {k: {} for k in ("levels", "monsters", "items", "recipes", "shops")}
    items, recipes = data["items"], data["recipes"]

    for cls in cfg.classes or [None]:
        for level in range(1, cfg.max_level + 1):
            stats = cfg.hero_at(level)
            for stat, by in (cfg.classes[cls] if cls else {}).items():
                stats[stat] *= by
            xp = xp_at(level) * cfg.feel["fights_per_level"] if level < cfg.max_level else 0
            _add(data["levels"], f"{slug(cls)}_{level}" if cls else str(level),
                 {**({"class": cls} if cls else {}), "level": level, "xp": round(xp),
                  **{k: _num(v) for k, v in stats.items()}})

    rarities = list(cfg.rarities)
    for region, (lo, hi) in zip(cfg.regions, bands(cfg.max_level, len(cfg.regions))):
        key, hero, gold = slug(region), cfg.hero_at(lo), gold_at(lo)
        sells, trophies = [], []

        word = _pick(cfg, "materials", key, 1)[0]
        material = f"{key}_{slug(word)}"
        _add(items, material, {"name": _title(f"{region} {word}"), "kind": "material", "region": key, "level": lo,
                               "price": max(1, gold // 2), "sell": gold // 8})
        potion = f"{key}_potion"
        _add(items, potion, {"name": _title(f"{region} potion"), "kind": "potion", "region": key, "level": lo,
                             "price": gold * 2, "sell": gold // 2, "heals": max(1, round(hero["hp"] / 2))})
        _add(recipes, potion, {"makes": potion, "count": 1, "needs": {material: 2}})
        sells.append(potion)

        basic = max(1, round(gold * cfg.feel["fights_per_item"]))
        for slot, stat in cfg.slots.items():
            below = None
            for i, rarity in enumerate(rarities):
                gear = f"{key}_{slug(rarity)}_{slug(slot)}"
                price = basic * (i + 1)
                _add(items, gear, {
                    "name": _title(f"{rarity} {region} {slot}"), "kind": "gear", "region": key, "level": lo,
                    "slot": slot, "rarity": rarity, stat: max(1, round(hero[stat] * GEAR_SHARE * cfg.rarities[rarity])),
                    # A crafted piece never sells for more than the basic one it is made from.
                    "price": price, "sell": min(price // 4, basic // 2)})
                if i == 0:
                    sells.append(gear)
                elif i == len(rarities) - 1:
                    trophies.append(gear)
                else:
                    _add(recipes, gear, {"makes": gear, "count": 1, "needs": {below: 1, material: 5}})
                below = gear
        _add(data["shops"], f"{key}_shop", {"name": _title(f"{region} shop"), "region": key, "sells": sells})

        pack = [(w, lo + round((hi - lo) * spot(j)), False)
                for j, w in enumerate(_pick(cfg, "monsters", key, cfg.monsters_per_region))]
        pack.append((_pick(cfg, "bosses", key, 1)[0], hi, True))
        for word, level, boss in pack:
            drops = [{"item": material, "chance": 1 if boss else 0.5, "min": 1, "max": 2}]
            if boss:
                drops += [{"item": t, "chance": 0.25, "min": 1, "max": 1} for t in trophies]
            _add(data["monsters"], f"{key}_{slug(word)}",
                 _monster(cfg, items, f"{key}_{slug(word)}", _title(f"{region} {word}"), key, level, boss, drops))
    return data


def _monster(cfg: Config, items: dict, key: str, name: str, region: str, level: int, boss: bool, drops: list) -> dict:
    rng = random.Random(f"{cfg.seed}/{key}")
    kill = cfg.feel["hits_to_kill"] * rng.uniform(1 - VARY, 1 + VARY) * (BOSS_KILL if boss else 1)
    die = cfg.feel["hits_to_die"] * rng.uniform(1 - VARY, 1 + VARY) / (BOSS_HURT if boss else 1)
    hero = geared(cfg.hero_at(level), level, items, cfg)
    defense = round(hero["attack"] / 4 if cfg.damage == "subtract" else hero["defense"] / 2)
    loot = BOSS_LOOT if boss else 1
    return {"name": name, "region": region, "level": level, "boss": boss,
            "hp": max(1, round(hit(hero["attack"], defense, cfg.damage) * kill)),
            "attack": max(1, round(attack_for(hero["hp"] / die, hero["defense"], cfg.damage))),
            "defense": defense, "xp": xp_at(level) * loot, "gold": gold_at(level) * loot, "drops": drops}
