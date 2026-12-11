import copy
import json
import subprocess

import pytest

from rpgdata_lab import sim
from rpgdata_lab.check import check
from rpgdata_lab.cli import main
from rpgdata_lab.config import parse
from rpgdata_lab.generate import generate


def played(change=None, **raw):
    raw.setdefault("sim", {"runs": 10})
    cfg = parse(raw)
    data = generate(cfg)
    if change:
        data = copy.deepcopy(data)
        change(data)
    assert check(data, cfg)[0] == []
    return sim.play(data, cfg), cfg


def test_the_defaults_can_be_finished():
    (res,), cfg = played()
    assert not res.stuck and list(res.runs[0].regions) == ["forest", "desert", "mine", "swamp", "castle"]
    text = sim.report([res], cfg)
    assert "castle" in text and "level 50" in text and "stuck" not in text


def test_same_seed_same_play():
    assert played()[0][0].runs == played()[0][0].runs
    assert played()[0][0].runs != played(seed=2)[0][0].runs


def test_potions_are_what_beats_the_bosses():
    (with_, ), _ = played()
    (without, ), cfg = played(sim={"runs": 10, "potions": 0})
    assert not with_.stuck and sum(without.stuck.values()) == 10
    assert "keeps losing to" in sim.report([without], cfg)


def test_gear_helps():
    def no_gear(d):
        for it in d["items"].values():
            if it["kind"] == "gear":
                it["level"] = 99
    assert sum(played()[0][0].stuck.values()) < sum(played(no_gear)[0][0].stuck.values())


@pytest.mark.parametrize("change", [
    lambda d: [m.update(hp=10**9) for m in d["monsters"].values()],             # cannot be killed
    lambda d: [m.update(xp=0) for m in d["monsters"].values()],                 # teach nothing
    lambda d: [m.update(hp=10**9, attack=0) for m in d["monsters"].values()],   # neither side ever wins
    lambda d: [r.update(hp=0) for r in d["levels"].values()],                   # dead from the start
    lambda d: [d["monsters"].pop(i) for i in list(d["monsters"]) if not d["monsters"][i]["boss"]],
])
@pytest.mark.parametrize("damage", ["subtract", "ratio"])
def test_hopeless_data_ends_as_stuck(change, damage):
    (res,), cfg = played(change, damage=damage, sim={"runs": 2})
    assert sum(res.stuck.values()) == 2 and "stuck: 2 of 2" in sim.report([res], cfg)


@pytest.mark.parametrize("change", [
    lambda d: [d["monsters"].pop(i) for i in list(d["monsters"]) if d["monsters"][i]["boss"]],      # no bosses
    lambda d: [m.pop("boss") for m in d["monsters"].values()],
    lambda d: [m.pop("region") for m in d["monsters"].values() if not m["boss"]],
    lambda d: d["shops"].pop("mine_shop"),
    lambda d: [s.pop("region") for s in d["shops"].values()],
    lambda d: d["recipes"].clear(),
    lambda d: d["monsters"].update(extra={**d["monsters"]["castle_" + next(i for i in d["monsters"] if i.startswith("castle") and d["monsters"][i]["boss"]).split("_", 1)[1]], "name": "Second"}),
    lambda d: [m.update(level=m["level"] + 3) for m in d["monsters"].values()],     # nothing at level 1, a boss past the cap
    lambda d: d["items"].update(odd={"name": "Odd", "kind": "gear", "level": 1, "price": 0, "sell": 0, "slot": "new", "rarity": "none"}),
    lambda d: d["items"]["forest_potion"].pop("heals"),
])
def test_hand_made_shapes_do_not_crash(change):
    (res,), cfg = played(change, sim={"runs": 2})
    assert len(res.runs) == 2 and sim.report([res], cfg)


def test_each_class_plays(capsys):
    res, cfg = played(classes={"warrior": {"hp": 3}, "frail": {"hp": 0.2}}, sim={"runs": 5})
    assert [r.cls for r in res] == ["warrior", "frail"] and not res[0].stuck and res[1].stuck
    assert "== frail" in sim.report(res, cfg)


def test_data_with_no_regions_still_has_bosses():
    (res,), _ = played(lambda d: [m.pop("region") for m in d["monsters"].values()], sim={"runs": 2})
    assert all(r.regions[""].tries >= 5 for r in res.runs)


def test_a_region_ends_with_its_boss():
    (res,), _ = played(lambda d: [m.update(level=45) for m in d["monsters"].values() if m["boss"] and m["region"] == "castle"])
    assert not res.stuck and all(x.regions["castle"].beaten < 50 for x in res.runs)


def test_rare_names_what_only_drops_give():
    (res,), cfg = played()
    text = sim.report([res], cfg)
    assert "rare: forest_rare_weapon and 9 more: 4 fights" in text and "9 for the unluckiest 10%" in text


def test_the_rarest_drops():
    def only(data):
        for m in data["monsters"].values():
            m["drops"] = [d for d in m["drops"] if d["item"] != "forest_rare_weapon"]
        data["monsters"]["forest_imp"]["drops"].append({"item": "forest_rare_weapon", "chance": 1e-7})
    (res,), cfg = played(only)
    assert "rare: forest_rare_weapon: 10,000,000 fights" in sim.report([res], cfg)


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert capsys.readouterr().out.startswith("rpgdata ")


def test_slow_levels():
    def greedy(d):
        d["levels"]["20"]["xp"] *= 5
    (res,), cfg = played(greedy)
    assert "slow: level 20 to 21 takes" in sim.report([res], cfg)


def test_columns_line_up_with_korean_names():
    (res,), cfg = played(regions=["숲", "아주 넓은 사막"], max_level=10, sim={"runs": 1})
    lines = sim.table(sim._rows(res)).splitlines()
    assert len({sim.width(x) for x in lines}) == 1


# --- the commands

@pytest.fixture
def repo(tmp_path):
    home = tmp_path / "게임 folder"
    home.mkdir()
    (home / "rpg.toml").write_text("[sim]\nruns = 5\n", encoding="utf-8")
    git(home, "init", "-q", "-b", "main")
    assert run(home, "gen") == 0
    commit(home)
    return home


def git(home, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-C", str(home), *args],
                   check=True, capture_output=True)


def commit(home):
    git(home, "add", "-A")
    git(home, "commit", "-qm", "x")


def run(home, cmd, *args):
    return main([cmd, *[a for a in args if not a.startswith("--")], str(home / "rpg.toml"), *[a for a in args if a.startswith("--")]])


def edit(home, kind, change):
    path = home / "data" / f"{kind}.json"
    t = json.loads(path.read_text(encoding="utf-8"))
    change(t)
    path.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")


def out(home, capsys, *args, code=0):
    capsys.readouterr()
    assert run(home, "diff", *args) == code
    got = capsys.readouterr()
    return got.out if code == 0 else got.err


def foe(home):
    return next(iter(json.loads((home / "data" / "monsters.json").read_text(encoding="utf-8"))))


def test_sim_command(repo, capsys):
    assert run(repo, "sim", "--strict") == 0 and "5 runs, seed 1" in capsys.readouterr().out
    edit(repo, "monsters", lambda t: [m.update(hp=10**9) for m in t.values()])
    assert run(repo, "sim") == 0 and run(repo, "sim", "--strict") == 1
    edit(repo, "monsters", lambda t: t.clear())
    assert run(repo, "sim") == 1 and "no monsters" in capsys.readouterr().out
    edit(repo, "levels", lambda t: t.pop("9"))
    assert run(repo, "sim") == 1 and "level 9 missing" in capsys.readouterr().out


def test_diff_nothing(repo, capsys):
    assert out(repo, capsys, "HEAD").strip() == "Nothing changed since HEAD."


def test_diff_a_changed_record(repo, capsys):
    i = foe(repo)
    edit(repo, "monsters", lambda t: t[i].update(hp=900))
    text = out(repo, capsys, "HEAD")
    assert f"monsters.json: {i}: hp " in text and "-> 900 (hits to kill" in text
    assert "fights to the end" in text and "new warning: " in text
    commit(repo)
    git(repo, "tag", "bad")
    edit(repo, "monsters", lambda t: t[i].update(hp=48))
    assert "fixed: " in out(repo, capsys, "bad")


def test_diff_added_removed_and_fields(repo, capsys):
    i = foe(repo)

    def change(t):
        t["new_one"] = {**t[i], "name": "New"}
        t[i]["note"] = "x"
        del t[i]["region"]
    edit(repo, "monsters", change)
    edit(repo, "shops", lambda t: t.pop("castle_shop"))
    text = out(repo, capsys, "HEAD")
    assert "new_one: added" in text and "castle_shop: removed" in text and "note added: x" in text and "region removed" in text


def test_diff_tells_of_monsters_nobody_touched(repo, capsys):
    edit(repo, "items", lambda t: [it.update(attack=it["attack"] * 5) for it in t.values() if "attack" in it])
    assert "monsters play differently because of other changes" in out(repo, capsys, "HEAD")


def test_diff_compares_with_where_the_branch_left(repo, capsys):
    git(repo, "checkout", "-qb", "mine")
    git(repo, "checkout", "-q", "main")
    edit(repo, "monsters", lambda t: t[foe(repo)].update(hp=900))
    commit(repo)
    git(repo, "checkout", "-q", "mine")
    assert "Nothing changed" in out(repo, capsys, "main")


def test_diff_a_renamed_field_is_no_change(repo, capsys):
    (repo / "rpg.toml").write_text('[sim]\nruns = 5\n[fields.monsters]\nhp = "max_hp"\n', encoding="utf-8")
    run(repo, "gen")
    assert "Nothing changed" in out(repo, capsys, "HEAD")


def test_diff_changed_settings(repo, capsys):
    (repo / "rpg.toml").write_text("[sim]\nruns = 4\n", encoding="utf-8")
    assert "settings in rpg.toml changed" in out(repo, capsys, "HEAD")


def test_diff_with_errors_on_one_side(repo, capsys):
    edit(repo, "shops", lambda t: t["forest_shop"]["sells"].append("nothing"))
    text = out(repo, capsys, "HEAD")
    assert "new error: shops.json: forest_shop" in text and "Not played through" in text and "fights to the end" not in text
    commit(repo)
    edit(repo, "shops", lambda t: t["forest_shop"]["sells"].remove("nothing"))
    assert "fixed: shops.json" in out(repo, capsys, "HEAD")


def test_diff_tells_records_with_numbers_apart(repo, capsys):
    edit(repo, "levels", lambda t: t["1"].update(xp=9999))
    commit(repo)
    edit(repo, "levels", lambda t: t["8"].update(xp=9999))
    assert "new warning: levels.json: 8: xp" in out(repo, capsys, "HEAD")


def test_diff_before_there_was_data(repo, capsys):
    git(repo, "checkout", "-q", "--orphan", "fresh")
    git(repo, "rm", "-rq", "--cached", ".")
    (repo / "other.txt").write_text("x", encoding="utf-8")
    git(repo, "add", "other.txt")
    git(repo, "commit", "-qm", "x")
    text = out(repo, capsys, "HEAD")
    assert "no data at HEAD yet" in text and "fights to the end" in text
    assert "where this branch left" in out(repo, capsys, "main", code=1)


def test_diff_when_the_old_data_cannot_be_read(repo, capsys):
    good = (repo / "data" / "items.json").read_bytes()
    (repo / "data" / "items.json").write_text("{", encoding="utf-8")
    commit(repo)
    (repo / "data" / "items.json").write_bytes(good)
    assert "cannot be read" in out(repo, capsys, "HEAD")


def test_diff_where_it_cannot_work(repo, tmp_path, capsys):
    assert "does not know 'nowhere'" in out(repo, capsys, "nowhere", code=1)
    (repo / "data" / "items.json").write_text("{", encoding="utf-8")
    assert "items.json" in out(repo, capsys, "HEAD", code=1)
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "rpg.toml").write_text("", encoding="utf-8")
    run(plain, "gen")
    assert "git" in out(plain, capsys, "HEAD", code=1)


def test_diff_markdown_is_a_table_names_cannot_break(repo, capsys):
    i = foe(repo)
    edit(repo, "monsters", lambda t: t[i].update(name="a|b <img>\nc", hp=900))
    text = out(repo, capsys, "HEAD", "--markdown")
    row = next(x for x in text.splitlines() if x.startswith(f"| {i} |"))
    assert text.startswith("### RPG data") and "a\\|b &lt;img>" in row and "<img" not in text


def test_diff_long_lists_are_cut(repo, capsys):
    edit(repo, "levels", lambda t: [r.update(xp=r["xp"] + 1) for r in t.values()])
    text = out(repo, capsys, "HEAD")
    assert "levels.json: ... and 20 more" in text
