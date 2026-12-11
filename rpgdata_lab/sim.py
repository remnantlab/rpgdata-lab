"""Play the data through from level 1, many times, with a hero who only fights, shops and crafts."""
from __future__ import annotations

import math
import random
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .config import Config
from .generate import hit

GIVE_UP = 50            # losses in one region, against bosses or against the rest, before a run counts as stuck
SLOW, RICH = 1.5, 3     # reported above this many times the fights asked for, the dearest thing on sale
STATS = ("hp", "attack", "defense")


@dataclass
class Region:
    """One region as it went in one run."""
    fights: int = 0
    lost: int = 0
    tries: int = 0          # fights with its bosses
    potions: int = 0        # drunk in those
    beaten: int | None = None
    gold: int = 0


@dataclass
class Run:
    regions: dict[str, Region] = field(default_factory=dict)
    per_level: dict[int, int] = field(default_factory=dict)     # fights each level took, for the levels gained
    stuck: str | None = None
    gold: float = 0


@dataclass
class Result:
    cls: str | None
    runs: list[Run]
    world: "World"

    @property
    def stuck(self) -> Counter:
        return Counter(r.stuck for r in self.runs if r.stuck)

    @property
    def done(self) -> list[Run]:
        return [r for r in self.runs if not r.stuck]

    def fights(self) -> float | None:
        return _mean([sum(x.fights for x in r.regions.values()) for r in self.done])

    def gold(self) -> float | None:
        return _mean([r.gold for r in self.done])


def _mean(values: list) -> float | None:
    return sum(values) / len(values) if values else None


class World:
    """The data, sorted into the order a hero meets it."""

    def __init__(self, data: dict, cfg: Config, cls: str | None):
        self.cfg, self.items = cfg, data["items"]
        self.levels = {r["level"]: r for r in data["levels"].values() if r.get("class") == cls}
        self.monsters = data["monsters"]
        by_region: dict = defaultdict(list)
        for m in data["monsters"].values():
            by_region[m["region"] if isinstance(m.get("region"), str) else ""].append(m)
        # Monsters of no region are met anywhere, unless no monster has one.
        loose = by_region.pop("", []) if len(by_region) > 1 else []
        self.open_first = [m for m in loose if not m.get("boss")]
        self.order = sorted(by_region, key=lambda r: min(m["level"] for m in by_region[r])) or [""]
        self.plain = {r: [m for m in by_region[r] if not m.get("boss")] for r in self.order}
        self.bosses = {r: sorted((m for m in by_region[r] if m.get("boss")), key=lambda m: m["level"]) for r in self.order}
        self.starts = {r: min((m["level"] for m in by_region[r]), default=1) for r in self.order}
        self.sells: dict = defaultdict(list)
        for shop in data["shops"].values():
            r = shop.get("region")
            self.sells[r if r in self.order else ""] += shop["sells"]
        self.score = {i: sum(it.get(s, 0) for s in STATS) for i, it in self.items.items() if it["kind"] == "gear"}
        self.recipes = [r for r in data["recipes"].values() if r["makes"] in self.score and r["count"] >= 1]
        self.recipes.sort(key=lambda r: -self.score[r["makes"]])
        first = next(iter(cfg.rarities))
        self.starting = [i for i in self.score if self.items[i]["rarity"] == first and self.items[i]["level"] <= 1]


class Hero:
    def __init__(self, world: World, rng: random.Random):
        self.w, self.rng = world, rng
        self.level, self.xp, self.gold, self.fights = 1, 0, 0, 0
        self.bag: Counter = Counter(world.starting)
        self.potions: list[float] = []      # what each one heals, weakest first
        self.dress()

    def dress(self) -> None:
        w, best = self.w, {}
        for i, n in self.bag.items():
            if n > 0 and i in w.score and w.items[i]["level"] <= self.level:
                slot = w.items[i]["slot"]
                if slot not in best or w.score[i] > w.score[best[slot]]:
                    best[slot] = i
        self.worn = best
        own = w.levels[self.level]
        self.stats = {s: own[s] + sum(w.items[i].get(s, 0) for i in best.values()) for s in STATS}

    def better(self, item: str) -> bool:
        w, slot = self.w, self.w.items[item]["slot"]
        return w.items[item]["level"] <= self.level and w.score[item] > (w.score[self.worn[slot]] if slot in self.worn else 0)

    def shop(self, gear: list[str], potions: list[str]) -> None:
        """gear and potions: what the open shops sell, best first."""
        items = self.w.items
        for i in gear:
            if self.gold >= items[i]["price"] and self.better(i):
                self.gold -= items[i]["price"]
                self.bag[i] += 1
                self.dress()
        for r in self.w.recipes:
            if self.better(r["makes"]) and all(self.bag[n] >= v for n, v in r["needs"].items()):
                for n, v in r["needs"].items():
                    self.bag[n] -= v
                self.bag[r["makes"]] += int(r["count"])
                self.dress()
        for i in potions:
            while len(self.potions) < self.w.cfg.sim["potions"] and self.gold >= items[i]["price"]:
                self.gold -= items[i]["price"]
                self.potions.append(items[i]["heals"])
        self.potions.sort()

    def fight(self, m: dict) -> tuple[bool, int]:
        """(won, potions drunk)"""
        cfg, rng, rule = self.w.cfg.sim, self.rng, self.w.cfg.damage
        mine, theirs = hit(self.stats["attack"], m["defense"], rule), hit(m["attack"], self.stats["defense"], rule)
        full, hp, left, drunk = self.stats["hp"], self.stats["hp"], m["hp"], 0

        def swing(base: float) -> float:
            base *= 1 + rng.uniform(-cfg["spread"], cfg["spread"])
            return base * cfg["crit_damage"] if rng.random() < cfg["crit_chance"] else base

        for _ in range(1000):       # two who cannot hurt each other would never stop
            if hp < full / 2 and self.potions:
                hp, drunk = min(full, hp + self.potions.pop()), drunk + 1
            else:
                left -= swing(mine)
                if left <= 0:
                    return True, drunk
            hp -= swing(theirs)
            if hp <= 0:
                break
        return False, drunk

    def win(self, m: dict, run: Run) -> None:
        self.gold += m["gold"]
        self.xp += m["xp"]
        for d in m["drops"]:
            if self.rng.random() < d["chance"]:
                self.bag[d["item"]] += self.rng.randint(int(d.get("min", 1)), int(d.get("max", 1)))
        while self.level < self.w.cfg.max_level and self.xp >= self.w.levels[self.level]["xp"]:
            self.xp -= self.w.levels[self.level]["xp"]
            run.per_level[self.level] = self.fights
            self.level, self.fights = self.level + 1, 0
        self.dress()


def play_once(w: World, rng: random.Random) -> Run:
    hero, run, top = Hero(w, rng), Run(), w.cfg.max_level
    too_long = max(1000, 20 * w.cfg.feel["fights_per_level"])
    pool, sells = list(w.open_first), list(w.sells[""])
    for n, region in enumerate(w.order):
        row = run.regions.setdefault(region, Region())
        pool = sorted(pool + w.plain[region], key=lambda m: m["level"])
        sells += w.sells[region]
        gear = sorted({i for i in sells if i in w.score}, key=lambda i: (-w.score[i], i))
        potions = sorted({i for i in sells if w.items[i].get("heals", 0) > 0}, key=lambda i: (-w.items[i]["heals"], i))
        bosses = list(w.bosses[region])
        # A region is left by beating its bosses, or, without any, by reaching the next one's level.
        leave_at = 0 if bosses else min(w.starts[w.order[n + 1]] if n + 1 < len(w.order) else top, top)
        boss_lost, plain_lost, resting = 0, 0, False
        while bosses or hero.level < leave_at:
            hero.shop(gear, potions)
            boss = bosses and (not pool or (not resting and hero.level >= min(bosses[0]["level"], top)))
            if boss:
                m = bosses[0]
            elif pool:
                m = next((m for m in reversed(pool) if m["level"] <= hero.level), pool[0])
            else:
                run.stuck = f"{region}: nothing to fight at level {hero.level}"
                break
            resting = False
            won, drunk = hero.fight(m)
            row.fights += 1
            hero.fights += 1
            if boss:
                row.tries, row.potions = row.tries + 1, row.potions + drunk
            if won:
                hero.win(m, run)
                if boss:
                    bosses.pop(0)
                    row.beaten = hero.level
            else:
                row.lost += 1
                if boss:
                    boss_lost, resting = boss_lost + 1, True
                else:
                    plain_lost += 1
            if boss_lost >= GIVE_UP or plain_lost >= GIVE_UP:
                run.stuck = f"{region}: keeps losing to {m['name']} (level {m['level']})"
                break
            if hero.fights > too_long and hero.level < top:
                run.stuck = f"{region}: no way past level {hero.level}"
                break
        row.gold = hero.gold
        if run.stuck:
            break
    run.gold = hero.gold
    return run


def play(data: dict, cfg: Config) -> list[Result]:
    """One result for each class, or one in all. The data must have passed check()."""
    out = []
    for cls in cfg.classes or [None]:
        w = World(data, cfg, cls)
        out.append(Result(cls, [play_once(w, random.Random(f"{cfg.seed}/{cls}/{n}")) for n in range(cfg.sim["runs"])], w))
    return out


# --- reporting

def width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def table(rows: list[list[str]]) -> str:
    """Columns lined up: the first to the left, the rest to the right."""
    wide = [max(width(r[k]) for r in rows) for k in range(len(rows[0]))]
    return "\n".join("  ".join(c + " " * (wide[k] - width(c)) if k == 0 else " " * (wide[k] - width(c)) + c
                               for k, c in enumerate(r)).rstrip() for r in rows)


def report(results: list[Result], cfg: Config) -> str:
    out = [f"{cfg.sim['runs']} runs, seed {cfg.seed}"]
    for res in results:
        if res.cls:
            out += ["", f"== {res.cls}"]
        out += ["", table(_rows(res)), ""]
        for why, n in res.stuck.most_common(5):
            out.append(f"stuck: {n} of {len(res.runs)} runs: {why}")
        out += _slow(res, cfg)
        gold, dearest = res.gold(), max((res.world.items[i]["price"] for s in res.world.sells.values() for i in s), default=0)
        if gold is not None and gold > RICH * dearest:
            out.append(f"rich: {gold:,.0f} gold left at the end, when the dearest thing on sale costs {dearest:,}")
    out += _rare(results[0].world)
    return "\n".join(out).rstrip()


def _rows(res: Result) -> list[list[str]]:
    rows = [["region", "levels", "fights", "lost", "boss beaten at", "potions per boss fight", "gold left"]]
    w = res.world
    for r in w.order:
        seen = [x.regions[r] for x in res.runs if r in x.regions]
        levels = [m["level"] for m in w.plain[r] + w.bosses[r]]
        beaten = _mean([x.beaten for x in seen if x.beaten is not None])
        tries = sum(x.tries for x in seen)
        rows.append([r or "-", f"{min(levels)} to {max(levels)}" if levels else "-",
                     *([f"{_mean([x.fights for x in seen]):.0f}", f"{_mean([x.lost for x in seen]):.1f}"] if seen else ["-", "-"]),
                     f"level {beaten:.1f}".removesuffix(".0") if beaten is not None else "-",
                     f"{sum(x.potions for x in seen) / tries:.1f}" if tries else "-",
                     f"{_mean([x.gold for x in seen]):,.0f}" if seen else "-"])
    return rows


def _slow(res: Result, cfg: Config) -> list[str]:
    took: dict = defaultdict(list)
    for run in res.runs:
        for level, n in run.per_level.items():
            took[level].append(n)
    want = cfg.feel["fights_per_level"]
    slow = sorted(((_mean(v), k) for k, v in took.items() if _mean(v) > want * SLOW), reverse=True)
    out = [f"slow: level {k} to {k + 1} takes {n:.0f} fights, rpg.toml asks for {want:g}" for n, k in slow[:3]]
    if len(slow) > 3:
        out[-1] += f" (and {len(slow) - 3} more levels)"
    return out


def _rare(w: World) -> list[str]:
    """Things only a drop gives: how many of the fights they take."""
    made = {i for s in w.sells.values() for i in s} | {r["makes"] for r in w.recipes}
    best: dict[str, float] = {}
    for m in w.monsters.values():
        miss: dict[str, float] = {}
        for d in m["drops"]:
            miss[d["item"]] = miss.get(d["item"], 1) * (1 - d["chance"])
        for i, p in miss.items():
            best[i] = max(best.get(i, 0), 1 - p)
    by_chance: dict[float, list[str]] = defaultdict(list)
    for i, p in best.items():
        if i not in made and 0 < p < 0.5:
            by_chance[float(f"{p:.6g}")].append(i)
    out = []
    for p, names in sorted(by_chance.items())[:3]:
        more = f" and {len(names) - 1} more" if len(names) > 1 else ""
        out.append(f"rare: {names[0]}{more}: {1 / p:,.0f} fights with the right monster on average, "
                   f"{math.ceil(math.log(0.1) / math.log1p(-p)):,} for the unluckiest 10%")
    return out
