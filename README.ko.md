# rpgdata-lab

[English](https://github.com/remnantlab/rpgdata-lab/blob/main/README.md) · **한국어** · [日本語](https://github.com/remnantlab/rpgdata-lab/blob/main/README.ja.md) · [简体中文](https://github.com/remnantlab/rpgdata-lab/blob/main/README.zh-CN.md)

설정 몇 줄로 밸런스가 맞는 RPG 데이터 뼈대를 만들고, 손으로 고친 뒤에도 어긋난 곳이 없는지 검사합니다.

```
$ rpgdata gen
50 levels, 20 monsters, 40 items, 15 recipes, 5 shops -> data
```

- **느낌을 적으면 됩니다.** "몬스터는 4대에 잡고, 12번 싸우면 레벨업"처럼 적으면 체력, 공격력, 경험치, 가격을 계산합니다.
- **고친 값은 남습니다.** 설정을 바꿔 다시 만들어도 손으로 고친 값은 그대로 둡니다.
- **어긋난 곳을 찾습니다.** 없는 아이템을 가리키는 드롭, 얻을 수 없는 아이템, 돈이 불어나는 제작법, 밸런스를 벗어난 몬스터를 알려 줍니다.
- **끝까지 플레이해 봅니다.** 1레벨부터 끝까지 200번 가상으로 플레이해, 이길 수 없는 보스와 돈이 남아도는 곳을 찾습니다.
- **바뀐 점을 설명합니다.** 무엇을 고쳤고 게임이 어떻게 달라지는지 PR에 보여 줍니다.
- **엔진을 가리지 않습니다.** 결과는 JSON이고, 원하면 CSV도 만듭니다. [Godot](https://github.com/remnantlab/rpgdata-lab/blob/main/examples/godot/rpg_data.gd)과 [Unity](https://github.com/remnantlab/rpgdata-lab/blob/main/examples/unity/RpgData.cs) 예제가 있습니다.
- **같은 시드는 같은 데이터를 만듭니다.** 몬스터를 하나 더해도 나머지는 바뀌지 않습니다.

## 설치

Python 3.11 이상이 필요합니다.

```
pip install rpgdata-lab
```

## 사용법

```
rpgdata init             # rpg.toml을 만듭니다
rpgdata gen              # data/ 폴더에 데이터를 만듭니다 (고친 값은 유지)
rpgdata gen --csv        # CSV도 만듭니다
rpgdata gen --fresh      # 전부 새로 만들고, 사라진 수정을 보여 줍니다
rpgdata check            # 데이터를 검사합니다
rpgdata check --strict   # 경고가 있어도 실패로 처리합니다
rpgdata sim              # 가상으로 플레이합니다 (--strict: 막히면 실패로 처리)
rpgdata diff origin/main # 무엇이 바뀌었고 어떤 영향이 있는지 보여 줍니다
```

`rpgdata check`는 오류가 있으면 실패하므로 CI에서 쓸 수 있습니다.

```
error: shops.json: forest_shop: sells: no item 'elixir' in items.json
```

이것을 고치면 다음으로 밸런스를 알려 줍니다.

```
warning: monsters.json: forest_bandit: hp 900: 81.8 hits to kill, rpg.toml asks for 4
```

## 가상 플레이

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

가상 주인공은 첫 등급 장비를 끼고 시작합니다. 자기 레벨 이하에서 가장 강한 몬스터와 싸우고, 더 좋은 장비를 사거나 만들고, 물약을 마시고, 보스의 레벨이 되면 보스에게 도전합니다.
한 지역에서 50번 지면 막힌 것으로 봅니다. 스킬, 파티, 도망은 없고, 물건을 팔지도 않습니다.

```toml
[sim]
runs = 200
spread = 0.1          # 피해가 위아래로 흔들리는 폭
crit_chance = 0.05
crit_damage = 1.5
potions = 5           # 싸움마다 가져가는 물약 수
```

- `slow`: 설정보다 레벨업이 많이 느린 구간
- `rich`: 돈이 많이 남을 때
- `rare`: 드롭으로만 얻는 아이템과 필요한 전투 수
- `stuck`: 막힌 판의 수와 이유

## PR에 바뀐 점 보여 주기

```
$ rpgdata diff origin/main
monsters.json: forest_imp: hp 70 -> 140 (hits to kill 4.4 -> 8.8)

                   before   after
fights to the end     608     608
stuck runs             0%      0%
gold left          26,966  26,798

new warning: monsters.json: forest_imp: hp 140: 8.8 hits to kill, rpg.toml asks for 4
```

지금 브랜치가 `origin/main`에서 갈라져 나온 시점과 비교하며, 커밋하지 않은 수정도 포함합니다.
아래 워크플로는 결과를 실행 요약 화면에 보여 줍니다.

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

PR 댓글로 달려면 작업에 쓰기 권한을 주세요. 포크에서 온 PR에는 댓글이 달리지 않습니다.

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

## 설정

모든 설정에 기본값이 있어서 `rpg.toml`이 비어 있어도 됩니다.

```toml
seed = 1
max_level = 50
regions = ["forest", "desert", "mine"]   # 숫자만 적어도 됩니다
monsters_per_region = 3                  # 여기에 보스가 하나 더해집니다
damage = "subtract"                      # 공격 - 방어. "ratio"는 공격 * 100 / (100 + 방어)

[feel]
hits_to_kill = 4        # 같은 레벨 몬스터를 잡는 데 필요한 공격 횟수
hits_to_die = 10        # 몇 대 맞으면 지는지
fights_per_level = 12   # 레벨업에 필요한 전투 수
fights_per_item = 8     # 기본 장비 하나를 사는 데 필요한 전투 수

[hero]                  # 1레벨 값과 레벨마다 느는 값
hp = [100, 12]
attack = [10, 2]
defense = [5, 1]
```

| 설정 | 하는 일 |
|---|---|
| `[attributes.str]` | 힘 같은 능력치입니다. `start`, `per_level`과 1점이 올려 주는 수치 `gives = { attack = 1 }`을 적습니다 |
| `[classes.warrior]` | 직업별 배율입니다(`hp = 1.2`). 적지 않으면 직업이 없습니다 |
| `[slots]` | 장비 칸과 그 칸이 올리는 수치입니다. 기본값은 `weapon = "attack"`, `armor = "defense"`입니다 |
| `[rarities]` | 등급별 배율입니다. 첫 등급은 상점, 마지막 등급은 보스, 그 사이는 제작으로 얻습니다 |
| `[fields.monsters]` | 파일의 칸 이름을 바꿉니다: `hp = "max_hp"` |
| `[words]` | 이름에 쓸 낱말 목록입니다: `regions`, `monsters`, `bosses`, `materials` |
| `tree = "tree.toml"` | [skilltree-lab](https://github.com/remnantlab/skilltree-lab) 설정 파일입니다. `tree.json`과 `skills.json`도 만듭니다 |

## 만들어지는 파일

| 파일 | 내용 |
|---|---|
| `levels.json` | 레벨별 능력치와 다음 레벨까지 필요한 경험치 |
| `monsters.json` | 지역, 레벨, 전투 수치, 경험치, 돈, 드롭 |
| `items.json` | 장비, 재료, 물약 |
| `recipes.json` | 제작법 |
| `shops.json` | 지역별 상점 |
| `.rpgdata.json` | 마지막으로 만든 값. 손으로 고친 값을 가려내는 데 씁니다. **데이터와 함께 커밋하세요** |

기록은 id로 찾으며, 이름이 같으면 id도 바뀌지 않습니다.
`tree.json`은 매번 새로 만듭니다. 트리는 트리 설정 파일에서 고치세요.

## 검사하는 것

| | |
|---|---|
| **오류** | 없는 아이템을 가리키는 곳 |
| | 빠진 칸, 숫자가 아닌 값, 음수, 잘못된 확률 |
| | 사거나 상점 물건으로 만들어 되팔면 돈이 남는 아이템 |
| | 자기 자신이 재료로 필요한 제작법 |
| | `levels.json`에 빠진 레벨 |
| **경고** | 상점, 드롭, 제작 어디에서도 얻을 수 없는 아이템 |
| | 근처에 몬스터가 없는 레벨 |
| | `[feel]`에서 30% 넘게 벗어난 몬스터, 경험치, 가격 |

밸런스 경고는 기본 장비를 낀 주인공 하나와 몬스터 하나가 주고받는 피해만 비교합니다. 스킬, 파티, 운은 계산하지 않습니다. 처음부터 끝까지 확인하려면 `rpgdata sim`을 쓰세요.

## 한계

완성된 게임이 아니라 뼈대를 만듭니다. 이름은 낱말을 이어 붙인 것이고, 전투는 공격과 방어만 계산합니다.
`check`, `sim`, `diff`는 `gen`이 만든 형식만 읽습니다. 다른 형식의 데이터는 읽지 못합니다.

## 라이선스

MIT
