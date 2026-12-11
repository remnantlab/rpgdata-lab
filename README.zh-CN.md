# rpgdata-lab

[English](https://github.com/remnantlab/rpgdata-lab/blob/main/README.md) · [한국어](https://github.com/remnantlab/rpgdata-lab/blob/main/README.ko.md) · [日本語](https://github.com/remnantlab/rpgdata-lab/blob/main/README.ja.md) · **简体中文**

用几行设置生成数值平衡的 RPG 数据骨架，手动修改之后再检查有没有出错。

```
$ rpgdata gen
50 levels, 20 monsters, 40 items, 15 recipes, 5 shops -> data
```

- **只要写下想要的手感。** 写“怪物挨 4 下就倒，打 12 场升一级”，生命、攻击、经验和价格会自动算出来。
- **手动修改会保留。** 换了设置重新生成，您改过的值也不会变。
- **找出哪里坏了。** 指向不存在物品的掉落、无法获得的物品、能无限赚钱的配方、偏离平衡的怪物。
- **不挑引擎。** 结果是 JSON，也可以输出 CSV。附有 Godot 和 Unity 示例。
- **种子相同，数据相同。** 多加一个怪物，其他怪物不会变。

## 安装

需要 Python 3.11 或更高版本。

```
pip install rpgdata-lab
```

## 用法

```
rpgdata init             # 生成 rpg.toml
rpgdata gen              # 在 data/ 中生成数据（保留手动修改）
rpgdata gen --csv        # 同时输出 CSV
rpgdata gen --fresh      # 全部重新生成，并列出丢弃的修改
rpgdata check            # 检查数据
rpgdata check --strict   # 有警告也算失败
```

`rpgdata check` 发现错误时会失败，可以放进 CI：

```
error: shops.json: forest_shop: sells: no item 'elixir' in items.json
warning: monsters.json: forest_bandit: hp 900: 81.8 hits to kill, rpg.toml asks for 4
```

## 设置

每项设置都有默认值，`rpg.toml` 留空也能用。

```toml
seed = 1
max_level = 50
regions = ["forest", "desert", "mine"]   # 也可以只写数量
monsters_per_region = 3                  # 另外再加一个首领
damage = "subtract"                      # 攻击 - 防御；"ratio" 为 攻击 * 100 / (100 + 防御)

[feel]
hits_to_kill = 4        # 打倒同级怪物需要几下
hits_to_die = 10        # 挨几下会输
fights_per_level = 12   # 升一级需要打几场
fights_per_item = 8     # 买一件基础装备需要打几场

[hero]                  # 1 级时的值，以及每级增加的值
hp = [100, 12]
attack = [10, 2]
defense = [5, 1]
```

| 设置 | 作用 |
|---|---|
| `[attributes.str]` | 力量之类的属性：`start`、`per_level`，以及每点提升的数值 `gives = { attack = 1 }` |
| `[classes.warrior]` | 职业的数值倍率（`hp = 1.2`）。不写就没有职业 |
| `[slots]` | 装备栏及其提升的数值。默认为 `weapon = "attack"`、`armor = "defense"` |
| `[rarities]` | 各品质的倍率。第一种在商店出售，最后一种由首领掉落，中间的靠制作 |
| `[fields.monsters]` | 修改文件中的字段名：`hp = "max_hp"` |
| `[words]` | 取名用的词表：`regions`、`monsters`、`bosses`、`materials` |
| `tree = "tree.toml"` | [skilltree-lab](https://github.com/remnantlab/skilltree-lab) 的设置文件，会同时生成 `tree.json` 和 `skills.json` |

## 生成的文件

| 文件 | 内容 |
|---|---|
| `levels.json` | 各等级的数值，以及升到下一级所需的经验 |
| `monsters.json` | 地区、等级、战斗数值、经验、金钱、掉落 |
| `items.json` | 装备、材料、药水 |
| `recipes.json` | 配方 |
| `shops.json` | 各地区的商店 |
| `.rpgdata.json` | 上一次生成的值，用来分辨哪些是手动修改。**请和数据一起提交** |

记录按 id 查找，名称不变则 id 不变。
`tree.json` 每次都会重新生成，请在技能树的设置文件里修改。

## 检查内容

| | |
|---|---|
| **错误** | 指向不存在的物品 |
| | 缺少字段、该填数字却不是数字、负数、不可能的概率 |
| | 买来或用商店货物制作后，卖出反而赚钱的物品 |
| | 需要自身作为材料的配方 |
| **警告** | 商店、掉落、制作都得不到的物品 |
| | 附近没有怪物的等级 |
| | 偏离 `[feel]` 超过 30% 的怪物、经验和价格 |

平衡警告只比较穿基础装备的一名主角与一只怪物的互相伤害，不模拟技能、队伍和运气。

## 局限

它生成的是骨架，不是完整的游戏：名称由词表拼成，战斗只计算攻击和防御。
`check` 只能读取 `gen` 生成的格式，无法检查其他格式的数据。

## 许可证

MIT
