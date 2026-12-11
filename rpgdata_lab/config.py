"""rpg.toml: defaults, reading and validation."""
from __future__ import annotations

import difflib
import math
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULTS = {
    "seed": 1,
    "max_level": 50,
    "regions": 5,
    "monsters_per_region": 3,
    "damage": "subtract",
    "tree": None,
    "feel": {"hits_to_kill": 4, "hits_to_die": 10, "fights_per_level": 12, "fights_per_item": 8},
    "sim": {"runs": 200, "spread": 0.1, "crit_chance": 0.05, "crit_damage": 1.5, "potions": 5},
    "hero": {"hp": [100, 12], "attack": [10, 2], "defense": [5, 1]},
    "attributes": {},
    "classes": {},
    "slots": {"weapon": "attack", "armor": "defense"},
    "rarities": {"common": 1, "uncommon": 1.25, "rare": 1.6},
    "words": {
        "regions": ["forest", "desert", "mine", "swamp", "castle", "tundra", "volcano", "ruins"],
        "monsters": ["wolf", "bandit", "spider", "bat", "golem", "slime", "ghost", "boar", "imp", "viper"],
        "bosses": ["king", "warlord", "wyrm", "colossus", "witch", "tyrant"],
        "materials": ["hide", "ore", "herb", "crystal", "bone", "silk"],
    },
    "fields": {},
}

# The fields of every record, by file. Hero stats and attributes are added where a file carries them.
FIELDS = {
    "levels": ["class", "level", "xp"],
    "monsters": ["name", "region", "level", "boss", "hp", "attack", "defense", "xp", "gold", "drops"],
    "items": ["name", "kind", "region", "level", "slot", "rarity", "price", "sell", "heals"],
    "recipes": ["makes", "count", "needs"],
    "shops": ["name", "region", "sells"],
    "skills": ["name", "tier", "cost", "power"],
}

TEMPLATE = '''# rpgdata-lab settings. Everything here has a default: delete what you do not need.
seed = 1
max_level = 50
regions = 5                 # or names: ["forest", "desert"]
monsters_per_region = 3     # plus one boss
damage = "subtract"         # attack - defense, or "ratio": attack * 100 / (100 + defense)
# tree = "tree.toml"        # a skilltree-lab settings file: also writes tree.json and skills.json

[feel]                      # how the game should play; the numbers follow from this
hits_to_kill = 4            # hits that bring down a monster of your level
hits_to_die = 10            # hits that bring you down
fights_per_level = 12
fights_per_item = 8         # fights that pay for a basic piece of gear

[sim]                       # how `rpgdata sim` plays
runs = 200
spread = 0.1                # damage goes up and down by this share
crit_chance = 0.05
crit_damage = 1.5
potions = 5                 # carried into each fight

[hero]                      # value at level 1, and what each level adds
hp = [100, 12]
attack = [10, 2]
defense = [5, 1]

# [attributes.str]          # points that raise the stats above
# start = 5
# per_level = 1
# gives = { attack = 1 }

# [classes.warrior]         # stat multipliers; without this section there are no classes
# hp = 1.2

# [slots]                   # gear slots and the stat each one raises
# weapon = "attack"
# armor = "defense"

# [rarities]                # first: sold in shops, between: crafted, last: dropped by bosses
# common = 1
# uncommon = 1.25
# rare = 1.6

# [fields.monsters]         # rename the fields of monsters.json
# hp = "max_hp"
'''


class ConfigError(Exception):
    pass


def slug(text: str) -> str:
    return re.sub(r"\W+", "_", text.lower()).strip("_")


@dataclass
class Config:
    seed: int | str
    max_level: int
    regions: list[str]
    monsters_per_region: int
    damage: str
    tree: Path | None
    feel: dict
    hero: dict
    attributes: dict
    classes: dict
    slots: dict
    rarities: dict
    words: dict
    fields: dict = field(default_factory=dict)
    sim: dict = field(default_factory=dict)

    def hero_at(self, level: int) -> dict:
        """The hero's attributes and stats at a level, with no gear and no class."""
        points = {n: a["start"] + a["per_level"] * (level - 1) for n, a in self.attributes.items()}
        stats = {n: base + step * (level - 1) for n, (base, step) in self.hero.items()}
        for n, a in self.attributes.items():
            for stat, each in a["gives"].items():
                stats[stat] += points[n] * each
        return {**points, **stats}


def _number(where: str, v, least: float = 0, above: bool = False):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < least or (above and v == least):
        raise ConfigError(f"{where}: {v!r} must be a number {'above' if above else 'of at least'} {least}")
    return v


def _whole(where: str, v, least: int):
    if isinstance(v, bool) or not isinstance(v, int) or v < least:
        raise ConfigError(f"{where}: {v!r} must be a whole number of at least {least}")
    return v


def _known(where: str, got, allowed) -> None:
    for k in got:
        if k not in allowed:
            near = difflib.get_close_matches(k, list(allowed), 1)
            raise ConfigError(f"{where}: unknown setting {k!r}" + (f", did you mean {near[0]!r}?" if near else ""))


def _table(where: str, v) -> dict:
    if not isinstance(v, dict):
        raise ConfigError(f"{where}: must be a [{where}] section")
    return v


def parse(raw: dict, folder: Path = Path(".")) -> Config:
    _known("rpg.toml", raw, DEFAULTS)
    c = {**DEFAULTS, **raw}
    for k, d in DEFAULTS.items():
        if isinstance(d, dict):
            _table(k, c[k])
    for k in ("feel", "words", "sim"):
        _known(f"[{k}]", c[k], DEFAULTS[k])
        c[k] = {**DEFAULTS[k], **c[k]}

    if isinstance(c["seed"], bool) or not isinstance(c["seed"], (int, str)):
        raise ConfigError(f"seed: {c['seed']!r} must be a whole number or text")
    _whole("max_level", c["max_level"], 1)
    _whole("monsters_per_region", c["monsters_per_region"], 0)
    if c["damage"] not in ("subtract", "ratio"):
        raise ConfigError(f"damage: {c['damage']!r} must be \"subtract\" or \"ratio\"")
    for k, v in c["feel"].items():
        _number(f"feel.{k}", v, 0, above=True)
    _whole("sim.runs", c["sim"]["runs"], 1)
    _whole("sim.potions", c["sim"]["potions"], 0)
    for k in ("spread", "crit_chance"):
        if _number(f"sim.{k}", c["sim"][k]) > 1:
            raise ConfigError(f"sim.{k}: {c['sim'][k]!r} must be between 0 and 1")
    _number("sim.crit_damage", c["sim"]["crit_damage"], 1)
    for k, v in c["words"].items():
        if not isinstance(v, list) or not v or not all(isinstance(w, str) and slug(w) for w in v):
            raise ConfigError(f"words.{k}: must be a list of words")
        if len({slug(w) for w in v}) != len(v):
            raise ConfigError(f"words.{k}: the same word twice")

    regions = c["regions"]
    if isinstance(regions, list):
        if not regions or not all(isinstance(r, str) and slug(r) for r in regions):
            raise ConfigError("regions: must be a number or a list of names")
        if len({slug(r) for r in regions}) != len(regions):
            raise ConfigError("regions: the same name twice")
    else:
        _whole("regions", regions, 1)
        words = c["words"]["regions"]
        regions = [*words, *(f"region {i + 1}" for i in range(len(words), regions))][:regions]
    if len(regions) > c["max_level"]:
        raise ConfigError(f"regions: {len(regions)} regions need max_level to be at least {len(regions)}")

    hero = c["hero"]
    for need in ("hp", "attack", "defense"):
        if need not in hero:
            raise ConfigError(f"[hero]: {need} is missing")
    for k, v in hero.items():
        if not isinstance(v, list) or len(v) != 2:
            raise ConfigError(f"hero.{k}: must be [value at level 1, added each level]")
        for n in v:
            _number(f"hero.{k}", n)
    for k in ("hp", "attack"):
        _number(f"hero.{k}", hero[k][0], 0, above=True)

    attributes = {}
    for n, a in c["attributes"].items():
        _table(f"attributes.{n}", a)
        _known(f"[attributes.{n}]", a, ("start", "per_level", "gives"))
        a = {"start": 0, "per_level": 0, "gives": {}, **a}
        _number(f"attributes.{n}.start", a["start"])
        _number(f"attributes.{n}.per_level", a["per_level"])
        _known(f"attributes.{n}.gives", _table(f"attributes.{n}.gives", a["gives"]), hero)
        for s, v in a["gives"].items():
            _number(f"attributes.{n}.gives.{s}", v)
        attributes[n] = a
    for n, k in c["classes"].items():
        if not slug(n):
            raise ConfigError(f"classes: {n!r} is not a usable name")
        _known(f"[classes.{n}]", _table(f"classes.{n}", k), hero)
        for s, v in k.items():
            _number(f"classes.{n}.{s}", v, 0, above=True)
    if len({slug(n) for n in c["classes"]}) != len(c["classes"]):
        raise ConfigError("classes: the same name twice")

    for n, s in c["slots"].items():
        if not isinstance(s, str) or s not in hero:
            raise ConfigError(f"slots.{n}: {s!r} is not a stat in [hero]")
    if not c["rarities"]:
        raise ConfigError("[rarities]: needs at least one")
    for n, v in c["rarities"].items():
        _number(f"rarities.{n}", v, 0, above=True)
    for k in ("slots", "rarities"):
        if not all(slug(n) for n in c[k]) or len({slug(n) for n in c[k]}) != len(c[k]):
            raise ConfigError(f"[{k}]: two names are the same, or one is not usable")

    taken = {f for fs in FIELDS.values() for f in fs} - {"hp", "attack", "defense"}
    for n in [*hero, *attributes]:
        if n in taken or (n in hero and n in attributes):
            raise ConfigError(f"{n!r} cannot name a stat: that name is already in use")

    _known("[fields]", c["fields"], FIELDS)
    for kind, names in c["fields"].items():
        allowed = list(FIELDS[kind])
        if kind == "items":
            allowed += hero
        if kind == "levels":
            allowed += [*hero, *attributes]
        _known(f"[fields.{kind}]", _table(f"fields.{kind}", names), allowed)
        if not all(isinstance(v, str) and v for v in names.values()):
            raise ConfigError(f"[fields.{kind}]: the new names must be text")
        final = [names.get(f, f) for f in allowed]
        if len(set(final)) != len(final):
            raise ConfigError(f"[fields.{kind}]: two fields end up with the same name")

    tree = c["tree"]
    if tree is not None:
        if not isinstance(tree, str) or not (folder / tree).is_file():
            raise ConfigError(f"tree: cannot find {tree!r}")
        tree = folder / tree
    return Config(**{**c, "regions": regions, "attributes": attributes, "tree": tree})


def load(path: Path) -> Config:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ConfigError(f"{path} not found; `rpgdata init` writes one") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise ConfigError(f"{path}: {e}") from None
    return parse(raw, path.parent)
