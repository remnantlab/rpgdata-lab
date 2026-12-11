import copy
import json

import pytest

from rpgdata_lab import store
from rpgdata_lab.check import check
from rpgdata_lab.cli import main
from rpgdata_lab.config import TEMPLATE, ConfigError, parse
from rpgdata_lab.generate import bands, generate


def made(**raw):
    cfg = parse(raw)
    return cfg, generate(cfg)


# --- generating

def test_defaults_are_the_promised_size_and_clean():
    cfg, d = made()
    assert {k: len(v) for k, v in d.items()} == {"levels": 50, "monsters": 20, "items": 40, "recipes": 15, "shops": 5}
    assert check(d, cfg) == ([], [])


def test_the_template_is_the_defaults():
    import tomllib
    assert generate(parse(tomllib.loads(TEMPLATE))) == made()[1]


def test_same_seed_same_data_other_seed_other_data():
    assert made()[1] == made()[1]
    assert made()[1]["monsters"] != made(seed=2)[1]["monsters"]


def test_one_more_monster_leaves_the_others_alone():
    few, more = made()[1]["monsters"], made(monsters_per_region=6)[1]["monsters"]
    assert len(more) == 35 and all(more[i] == m for i, m in few.items())


@pytest.mark.parametrize("top", [1, 2, 5, 10, 50, 99, 100])
def test_bands_cover_every_level_once(top):
    for n in range(1, top + 1):
        b = bands(top, n)
        assert [x for lo, hi in b for x in range(lo, hi + 1)] == list(range(1, top + 1)), (top, n)


@pytest.mark.parametrize("raw", [
    {"damage": "ratio"},
    {"hero": {"hp": [10, 12], "attack": [1, 0.5], "defense": [0, 10]}, "feel": {"hits_to_kill": 1, "hits_to_die": 1}},
    {"hero": {"hp": [10, 12], "attack": [1, 0], "defense": [0, 0]}, "feel": {"hits_to_kill": 20}},
    {"seed": 7}, {"seed": "words work too"},
    {"max_level": 100, "regions": 8}, {"max_level": 10, "regions": 2}, {"max_level": 100, "regions": 12, "monsters_per_region": 12},
    {"feel": {"hits_to_kill": 12, "hits_to_die": 3, "fights_per_level": 30, "fights_per_item": 20}},
    {"hero": {"hp": [1000, 250], "attack": [50, 20], "defense": [80, 30], "speed": [10, 0]}},
    {"rarities": {"plain": 1}}, {"rarities": {"plain": 1, "best": 9}},
    {"rarities": {"a": 1, "b": 2, "c": 5, "d": 12, "e": 40, "f": 99}},
    {"slots": {"sword": "attack", "ring": "attack", "helm": "defense", "boots": "hp"}}, {"slots": {}},
    {"classes": {"warrior": {"hp": 2}, "mage": {"attack": 1.5}}},
    {"regions": ["숲", "사막"], "max_level": 20},
])
def test_any_settings_pass_their_own_check(raw):
    cfg, d = made(**raw)
    assert check(d, cfg) == ([], [])


def test_attributes_raise_stats():
    cfg, d = made(attributes={"con": {"start": 5, "per_level": 2, "gives": {"hp": 6}}})
    assert d["levels"]["3"]["con"] == 9 and d["levels"]["3"]["hp"] == 124 + 54
    assert check(d, cfg) == ([], [])


def test_classes_multiply():
    _, d = made(classes={"warrior": {"hp": 2}, "mage": {}})
    assert d["levels"]["warrior_1"]["hp"] == 200 and d["levels"]["mage_1"]["hp"] == 100


# --- settings

@pytest.mark.parametrize("raw, says", [
    ({"max_levle": 3}, "max_level"),
    ({"feel": {"hits": 1}}, "hits"),
    ({"feel": {"hits_to_kill": 0}}, "hits_to_kill"),
    ({"feel": 3}, "feel"),
    ({"max_level": 4}, "regions"),
    ({"max_level": True}, "max_level"),
    ({"regions": ["a", "A"]}, "twice"),
    ({"regions": []}, "regions"),
    ({"hero": {"hp": [1, 1]}}, "attack"),
    ({"hero": {"hp": 5, "attack": [1, 1], "defense": [1, 1]}}, "hero.hp"),
    ({"hero": {"hp": [1, float("nan")], "attack": [1, 1], "defense": [1, 1]}}, "hero.hp"),
    ({"hero": {"hp": [9, 1], "attack": [1, 1], "defense": [1, 1], "level": [1, 1]}}, "level"),
    ({"slots": {"weapon": "power"}}, "power"),
    ({"slots": {"weapon": ["attack"]}}, "weapon"),
    ({"rarities": {}}, "rarities"),
    ({"damage": "magic"}, "damage"),
    ({"damage": ["ratio"]}, "damage"),
    ({"fields": {"monsters": {"hp": "attack"}}}, "same name"),
    ({"fields": {"monsters": {"hq": "x"}}}, "hq"),
    ({"fields": {"pets": {}}}, "pets"),
    ({"attributes": {"con": {"gives": {"luck": 1}}}}, "luck"),
    ({"tree": "nowhere.toml"}, "nowhere"),
    ({"words": {"monsters": []}}, "monsters"),
    ({"sim": {"runs": 0}}, "sim.runs"),
    ({"sim": {"spread": 2}}, "sim.spread"),
    ({"sim": {"lives": 2}}, "lives"),
])
def test_bad_settings_say_where(raw, says):
    with pytest.raises(ConfigError, match=says):
        generate(parse(raw))


# --- keeping hand edits

@pytest.fixture
def folder(tmp_path):
    (tmp_path / "rpg.toml").write_text("seed = 1\n", encoding="utf-8")
    run(tmp_path, "gen")
    return tmp_path


def run(folder, cmd, *more):
    return main([cmd, str(folder / "rpg.toml"), *more])


def table(folder, kind):
    return json.loads((folder / "data" / f"{kind}.json").read_text(encoding="utf-8"))


def edit(folder, kind, change):
    t = table(folder, kind)
    change(t)
    (folder / "data" / f"{kind}.json").write_text(json.dumps(t), encoding="utf-8")


def settings(folder, text):
    (folder / "rpg.toml").write_text(text, encoding="utf-8")


def test_edited_field_stays_and_the_rest_moves(folder):
    i = next(iter(table(folder, "monsters")))
    before = table(folder, "monsters")[i]
    edit(folder, "monsters", lambda t: t[i].update(hp=7))
    settings(folder, "[feel]\nhits_to_die = 3\n")
    for _ in range(2):
        assert run(folder, "gen") == 0
        after = table(folder, "monsters")[i]
        assert after["hp"] == 7 and after["attack"] > before["attack"]


def test_added_and_removed_records_and_fields(folder):
    a, b = list(table(folder, "monsters"))[:2]

    def change(t):
        del t[a]
        del t[b]["gold"]
        t[b]["note"] = "mine"
        t["dragon"] = {"name": "Dragon"}
    edit(folder, "monsters", change)
    settings(folder, "seed = 2\nregions = ['forest','desert','mine','swamp','castle']\n")
    for _ in range(2):
        assert run(folder, "gen") == 0
        t = table(folder, "monsters")
        assert a not in t and t["dragon"] == {"name": "Dragon"}
        if b in t:
            assert "gold" not in t[b] and t[b]["note"] == "mine"


def test_a_removed_record_stays_removed_when_its_region_comes_back(folder):
    i = next(i for i in table(folder, "monsters") if i.startswith("castle"))
    edit(folder, "monsters", lambda t: t.pop(i))
    for n in (4, 5, 4, 5):
        settings(folder, f"regions = {n}\n")
        assert run(folder, "gen") == 0
    assert i not in table(folder, "monsters") and any(m.startswith("castle") for m in table(folder, "monsters"))
    run(folder, "gen", "--fresh")
    assert i in table(folder, "monsters")


def test_records_the_settings_dropped(folder, capsys):
    edit(folder, "monsters", lambda t: t[next(i for i in t if i.startswith("castle"))].update(hp=7))
    settings(folder, "regions = 4\n")
    assert run(folder, "gen") == 0
    assert [m["hp"] for i, m in table(folder, "monsters").items() if i.startswith("castle")] == [7]
    assert "no longer in the settings" in capsys.readouterr().out


def test_renaming_a_field_carries_the_edit(folder):
    i = next(iter(table(folder, "monsters")))
    edit(folder, "monsters", lambda t: t[i].update(hp=7))
    settings(folder, '[fields.monsters]\nhp = "max_hp"\n')
    run(folder, "gen")
    assert table(folder, "monsters")[i]["max_hp"] == 7 and "hp" not in table(folder, "monsters")[i]
    settings(folder, "")
    run(folder, "gen")
    assert table(folder, "monsters")[i]["hp"] == 7


@pytest.mark.parametrize("break_it", [
    lambda d: (d / "items.json").write_text("{", encoding="utf-8"),
    lambda d: (d / "items.json").write_text('{"a": {}, "a": {}}', encoding="utf-8"),
    lambda d: (d / "items.json").write_text('[]', encoding="utf-8"),
    lambda d: (d / "items.json").unlink(),
    lambda d: (d / store.STATE).unlink(),
    lambda d: (d / store.STATE).write_text("[]", encoding="utf-8"),
    lambda d: (d / store.STATE).write_text('{"data": [], "fields": {}}', encoding="utf-8"),
    lambda d: (d / store.STATE).write_text('{"data": {"items": 3}, "fields": {}}', encoding="utf-8"),
    lambda d: (d / store.STATE).write_text('{"data": {"items": {"a": 3}}, "fields": {}}', encoding="utf-8"),
])
def test_nothing_is_written_when_the_folder_cannot_be_read(folder, break_it):
    d = folder / "data"
    break_it(d)
    settings(folder, "seed = 9\n")
    before = {p.name: p.read_bytes() for p in d.iterdir()}
    assert run(folder, "gen") == 1
    assert {p.name: p.read_bytes() for p in d.iterdir()} == before
    assert run(folder, "gen", "--fresh") == 0 and run(folder, "check") == 0


def test_fresh_lists_what_it_throws_away(folder, capsys):
    i = next(iter(table(folder, "monsters")))
    edit(folder, "monsters", lambda t: t[i].update(hp=7))
    run(folder, "gen", "--fresh")
    assert f"lost: monsters.json: {i}: hp changed by hand" in capsys.readouterr().out
    assert table(folder, "monsters") == made()[1]["monsters"]


# --- checking

def broken(kind, change, **raw):
    cfg, d = made(**raw)
    d = copy.deepcopy(d)
    change(d[kind])
    return check(d, cfg)


FOE, GEAR, BOOK, SHOP = "forest_wolf", "forest_common_weapon", "forest_uncommon_weapon", "forest_shop"
NAMES = {"words": {"monsters": ["wolf", "bat", "imp"]}}


@pytest.mark.parametrize("kind, change, says", [
    ("monsters", lambda t: t[FOE]["drops"].append({"item": "nothing", "chance": 1}), "nothing"),
    ("recipes", lambda t: t[BOOK]["needs"].update(nothing=1), "nothing"),
    ("shops", lambda t: t[SHOP]["sells"].append("nothing"), "nothing"),
    ("monsters", lambda t: t[FOE].pop("hp"), "hp is missing"),
    ("monsters", lambda t: t[FOE].update(hp="many"), "not a number"),
    ("monsters", lambda t: t[FOE].update(hp=-1), "below 0"),
    ("monsters", lambda t: t[FOE]["drops"][0].update(chance=1.5), "chance"),
    ("monsters", lambda t: t[FOE]["drops"][0].update(min=5, max=2), "range"),
    ("monsters", lambda t: t[FOE].update(drops="gold"), "list of drops"),
    ("items", lambda t: t[GEAR].pop("slot"), "slot is missing"),
    ("items", lambda t: t[GEAR].update(slot=["weapon"]), "slot must be text"),
    ("recipes", lambda t: t[BOOK].update(needs=[GEAR]), "items and counts"),
    ("shops", lambda t: t[SHOP].update(sells=None), "list of item"),
    ("items", lambda t: t[GEAR].update(sell=t[GEAR]["price"] + 1), "sold for"),
    ("recipes", lambda t: t.update(x={"makes": BOOK, "count": 9, "needs": {GEAR: 1}}), "sells for"),
    ("recipes", lambda t: t.update(x={"makes": GEAR, "count": 1, "needs": {BOOK: 1}}), "circle"),
    ("recipes", lambda t: t.update(x={"makes": GEAR, "count": 1, "needs": {GEAR: 1}}), "circle"),
    ("levels", lambda t: [t.pop(str(n)) for n in (7, 20, 21)], "level 7, 20 to 21 missing"),
])
def test_errors(kind, change, says):
    errors, _ = broken(kind, change, **NAMES)
    assert len(errors) == 1 and says in errors[0], errors


@pytest.mark.parametrize("kind, change, says", [
    ("shops", lambda t: t[SHOP]["sells"].remove(GEAR), GEAR),
    ("monsters", lambda t: [t.pop(i) for i in list(t) if i.startswith("castle") and not t[i]["boss"]], "no monster within 5"),
    ("monsters", lambda t: t[FOE].update(hp=t[FOE]["hp"] * 9), "hits to kill"),
    ("monsters", lambda t: t[FOE].update(attack=t[FOE]["attack"] * 9), "hits to kill the hero"),
    ("levels", lambda t: t["1"].update(xp=9999), "fights to level"),
    ("items", lambda t: t[GEAR].update(price=9999), "fights to buy"),
])
def test_warnings(kind, change, says):
    errors, warnings = broken(kind, change, **NAMES)
    assert not errors and any(says in w for w in warnings), warnings


def test_check_exit_codes_and_renamed_fields(folder, capsys):
    settings(folder, '[fields.monsters]\nhp = "max_hp"\n')
    run(folder, "gen")
    assert run(folder, "check", "--strict") == 0
    edit(folder, "monsters", lambda t: t[next(iter(t))].update(max_hp=9999))
    assert run(folder, "check") == 0 and run(folder, "check", "--strict") == 1
    assert "max_hp 9999" in capsys.readouterr().out
    edit(folder, "monsters", lambda t: t[next(iter(t))].pop("max_hp"))
    assert run(folder, "check") == 1


# --- files

def test_init_gen_check(tmp_path, capsys):
    assert run(tmp_path, "gen") == 1 and "rpgdata init" in capsys.readouterr().err
    assert run(tmp_path, "init") == 0 and run(tmp_path, "init") == 1
    assert run(tmp_path, "gen", "--csv") == 0 and run(tmp_path, "check", "--strict") == 0
    assert (tmp_path / "data" / "monsters.csv").read_text(encoding="utf-8-sig").startswith("id,name,region")


def test_gen_twice_changes_no_byte(folder):
    before = {p.name: p.read_bytes() for p in (folder / "data").iterdir()}
    run(folder, "gen")
    assert {p.name: p.read_bytes() for p in (folder / "data").iterdir()} == before


def test_tree(folder):
    (folder / "tree.toml").write_text('shape = "branch"\nseed = 4\ntiers = 3\n', encoding="utf-8")
    settings(folder, 'tree = "tree.toml"\n')
    assert run(folder, "gen") == 0 and run(folder, "check", "--strict") == 0
    nodes = json.loads((folder / "data" / "tree.json").read_text(encoding="utf-8"))["nodes"]
    assert set(table(folder, "skills")) == {n["label"] for n in nodes} and len(nodes) == len(table(folder, "skills"))
    for bad in ("shape = ", 'shape = "branch"\ntiers = "x"\n'):
        (folder / "tree.toml").write_text(bad, encoding="utf-8")
        assert run(folder, "gen") == 1
