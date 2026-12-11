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
- **엔진을 가리지 않습니다.** 결과는 JSON이고, 원하면 CSV도 만듭니다. Godot과 Unity 예제가 들어 있습니다.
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
```

`rpgdata check`는 오류가 있으면 실패하므로 CI에서 쓸 수 있습니다.

```
error: shops.json: forest_shop: sells: no item 'elixir' in items.json
warning: monsters.json: forest_bandit: hp 900: 81.8 hits to kill, rpg.toml asks for 4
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
| **경고** | 상점, 드롭, 제작 어디에서도 얻을 수 없는 아이템 |
| | 근처에 몬스터가 없는 레벨 |
| | `[feel]`에서 30% 넘게 벗어난 몬스터, 경험치, 가격 |

밸런스 경고는 기본 장비를 낀 주인공 하나와 몬스터 하나가 주고받는 피해만 비교합니다. 스킬, 파티, 운은 계산하지 않습니다.

## 한계

완성된 게임이 아니라 뼈대를 만듭니다. 이름은 낱말을 이어 붙인 것이고, 전투는 공격과 방어만 계산합니다.
`check`는 `gen`이 만든 형식만 읽습니다. 다른 형식의 데이터는 검사하지 못합니다.

## 라이선스

MIT
