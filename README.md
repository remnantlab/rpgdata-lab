# rpgdata-lab

**English** · [한국어](https://github.com/remnantlab/rpgdata-lab/blob/main/README.ko.md) · [日本語](https://github.com/remnantlab/rpgdata-lab/blob/main/README.ja.md) · [简体中文](https://github.com/remnantlab/rpgdata-lab/blob/main/README.zh-CN.md)

Generate a balanced skeleton of RPG data from a few settings, edit it by hand, and check that it still holds together.

```
$ rpgdata gen
50 levels, 20 monsters, 40 items, 15 recipes, 5 shops -> data
```

- **Say how it should feel.** "A monster falls in 4 hits, a level takes 12 fights": HP, attack, XP and prices follow.
- **Your edits stay.** Run it again with other settings: the values you changed by hand are left alone.
- **It finds what broke.** Drops that point nowhere, items nobody can get, recipes that print money, monsters that fell out of balance.
- **It plays the game through.** 200 runs from level 1 to the end show which boss nobody beats and where the gold piles up.
- **It explains a change.** In a pull request: what was edited, and what that does to the game.
- **Any engine.** The result is plain JSON, and CSV if you want it. Examples for [Godot](https://github.com/remnantlab/rpgdata-lab/blob/main/examples/godot/rpg_data.gd) and [Unity](https://github.com/remnantlab/rpgdata-lab/blob/main/examples/unity/RpgData.cs) are included.
- **Same seed, same data.** Adding one monster changes none of the others.

## Install

Python 3.11 or newer.

```
pip install rpgdata-lab
```

## Use

```
rpgdata init             # write rpg.toml
rpgdata gen              # write data/, keeping your edits
rpgdata gen --csv        # also as CSV
rpgdata gen --fresh      # start over: lists the edits it throws away
rpgdata check            # look for mistakes
rpgdata check --strict   # fail on warnings too
rpgdata sim              # play it through (--strict: fail when a run gets stuck)
rpgdata diff origin/main # what changed, and what that does
```

`rpgdata check` fails when something is wrong, so it can run in CI:

```
error: shops.json: forest_shop: sells: no item 'elixir' in items.json
```

Fix that, and it goes on to the balance:

```
warning: monsters.json: forest_bandit: hp 900: 81.8 hits to kill, rpg.toml asks for 4
```

## Play it through

```
$ rpgdata sim
200 runs, seed 1

region    levels  fights  lost  boss beaten at  potions per boss fight  gold left
forest    1 to 7      81   0.0         level 7                     5.0        712
desert   8 to 16     112   0.0        level 16                     4.3      2,941
mine    17 to 26     122   0.0        level 26                     3.3      7,417
swamp   27 to 38     149   0.4        level 38                     5.0     15,779
castle  39 to 50     145   0.0        level 50                     5.0     26,966

rich: 26,966 gold left at the end, when the dearest thing on sale costs 648
rare: forest_rare_weapon and 9 more: 4 fights with the right monster on average, 9 for the unluckiest 10%
```

The hero starts in the first rarity's gear, fights the strongest monster of at most their own level, buys and crafts
better gear, drinks potions, and fights each region's boss once they reach its level. After 50 losses in a region the run
counts as stuck. There are no skills, parties or running away, and nothing is ever sold.

```toml
[sim]
runs = 200
spread = 0.1          # damage goes up and down by this share
crit_chance = 0.05
crit_damage = 1.5
potions = 5           # carried into each fight
```

## Show a change in a pull request

```
$ rpgdata diff origin/main
monsters.json: forest_imp: hp 70 -> 140 (hits to kill 4.4 -> 8.8)

                   before   after
fights to the end     608     608
stuck runs             0%      0%
gold left          26,966  26,798

new warning: monsters.json: forest_imp: hp 140: 8.8 hits to kill, rpg.toml asks for 4
```

It compares with where your branch left `origin/main`, and includes work you have not committed.
This workflow puts it on the run's summary page:

```yaml
on: pull_request
jobs:
  data:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
        with:
          fetch-depth: 0
      - run: pip install rpgdata-lab
      - run: rpgdata diff origin/$GITHUB_BASE_REF --markdown >> $GITHUB_STEP_SUMMARY
      - run: rpgdata check
```

To post it as a comment instead, give the job these permissions. Pull requests from forks cannot comment:

```yaml
    permissions:
      contents: read
      pull-requests: write
    # ...
      - run: |
          rpgdata diff origin/$GITHUB_BASE_REF --markdown > diff.md
          gh pr comment ${{ github.event.number }} --body-file diff.md
        env:
          GH_TOKEN: ${{ github.token }}
```

## Settings

Every setting has a default, so an empty `rpg.toml` works.

```toml
seed = 1
max_level = 50
regions = ["forest", "desert", "mine"]   # or just a number
monsters_per_region = 3                  # plus one boss
damage = "subtract"                      # attack - defense, or "ratio": attack * 100 / (100 + defense)

[feel]
hits_to_kill = 4        # hits that bring down a monster of your level
hits_to_die = 10        # hits that bring you down
fights_per_level = 12
fights_per_item = 8     # fights that pay for a basic piece of gear

[hero]                  # value at level 1, and what each level adds
hp = [100, 12]
attack = [10, 2]
defense = [5, 1]
```

| Section | Does |
|---|---|
| `[attributes.str]` | points such as strength: `start`, `per_level`, and the stats each point raises, `gives = { attack = 1 }` |
| `[classes.warrior]` | stat multipliers for a class, `hp = 1.2`. There are no classes unless you add one |
| `[slots]` | gear slots and the stat each raises. Default: `weapon = "attack"`, `armor = "defense"` |
| `[rarities]` | strength of each rarity. The first is sold in shops, the last drops from bosses, the ones between are crafted |
| `[fields.monsters]` | renames fields in a file: `hp = "max_hp"` |
| `[words]` | word lists for names: `regions`, `monsters`, `bosses`, `materials` |
| `tree = "tree.toml"` | a [skilltree-lab](https://github.com/remnantlab/skilltree-lab) settings file: also writes `tree.json` and `skills.json` |

## Files

| File | Holds |
|---|---|
| `levels.json` | stats at each level, and the XP to reach the next one |
| `monsters.json` | region, level, stats, XP, gold, drops |
| `items.json` | gear, materials and potions |
| `recipes.json` | what is crafted from what |
| `shops.json` | one shop for each region |
| `.rpgdata.json` | what was generated last, so your edits can be told apart. **Commit it with the rest** |

Records are found by id, and an id never changes for the same names.
`tree.json` is written anew every time; change a tree through its settings file.

## What it checks

| | |
|---|---|
| **Errors** | references to items that do not exist |
| | missing fields, text where a number belongs, negative numbers, impossible chances |
| | things bought or made from shop goods that sell for more than they cost |
| | recipes that need their own result |
| | levels missing from `levels.json` |
| **Warnings** | items no shop, drop or recipe gives |
| | levels with no monster near them |
| | monsters, XP and prices more than 30% away from `[feel]` |

The balance warnings compare one hero in basic gear with one monster, hit for hit. They do not know skills, parties or luck; for a whole playthrough, use `rpgdata sim`.

## Limits

It makes a skeleton, not a finished game: names are put together from word lists, and the fight is attack against defense.
`check`, `sim` and `diff` read the files `gen` writes; they cannot read data laid out some other way.

## License

MIT
