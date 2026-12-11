# rpgdata-lab

[English](https://github.com/remnantlab/rpgdata-lab/blob/main/README.md) · [한국어](https://github.com/remnantlab/rpgdata-lab/blob/main/README.ko.md) · **日本語** · [简体中文](https://github.com/remnantlab/rpgdata-lab/blob/main/README.zh-CN.md)

数行の設定からバランスの取れたRPGデータの骨組みを作り、手で直したあとも壊れていないか検査します。

```
$ rpgdata gen
50 levels, 20 monsters, 40 items, 15 recipes, 5 shops -> data
```

- **手ごたえを書くだけです。**「モンスターは4発で倒れ、12回戦うとレベルアップ」のように書くと、HP、攻撃力、経験値、価格を計算します。
- **直した値は残ります。**設定を変えて作り直しても、手で直した値はそのままです。
- **壊れた所を見つけます。**存在しないアイテムを指すドロップ、入手できないアイテム、お金が増え続けるレシピ、バランスから外れたモンスターを知らせます。
- **最後まで遊んでみます。**レベル1から最後まで200回仮想でプレイし、誰も勝てないボスやお金が余る所を見つけます。
- **変更を説明します。**何を直し、ゲームがどう変わるのかをプルリクエストに表示します。
- **エンジンを選びません。**結果はJSONで、CSVも出力できます。[Godot](https://github.com/remnantlab/rpgdata-lab/blob/main/examples/godot/rpg_data.gd)と[Unity](https://github.com/remnantlab/rpgdata-lab/blob/main/examples/unity/RpgData.cs)の例が付いています。
- **同じシードからは同じデータができます。**モンスターを1体増やしても、ほかは変わりません。

## インストール

Python 3.11以上が必要です。

```
pip install rpgdata-lab
```

## 使い方

```
rpgdata init             # rpg.tomlを作ります
rpgdata gen              # data/にデータを作ります（直した値は残ります）
rpgdata gen --csv        # CSVも作ります
rpgdata gen --fresh      # すべて作り直し、消えた修正を表示します
rpgdata check            # データを検査します
rpgdata check --strict   # 警告も失敗として扱います
rpgdata sim              # 仮想でプレイします（--strict: 行き詰まると失敗）
rpgdata diff origin/main # 何が変わり、どう影響するかを表示します
```

`rpgdata check`はエラーがあると失敗するので、CIで使えます。

```
error: shops.json: forest_shop: sells: no item 'elixir' in items.json
```

これを直すと、次にバランスを知らせます。

```
warning: monsters.json: forest_bandit: hp 900: 81.8 hits to kill, rpg.toml asks for 4
```

## 仮想プレイ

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

仮想の主人公は最初の等級の装備を着けて始めます。自分のレベル以下で最も強いモンスターと戦い、より良い装備を買うか作り、薬を飲み、ボスのレベルに達したらボスに挑みます。
1つの地域で50回負けると、行き詰まったと見なします。スキル、パーティー、逃走はなく、物を売ることもありません。

```toml
[sim]
runs = 200
spread = 0.1          # ダメージが上下する幅
crit_chance = 0.05
crit_damage = 1.5
potions = 5           # 戦闘ごとに持っていく薬の数
```

## プルリクエストに変更を表示する

```
$ rpgdata diff origin/main
monsters.json: forest_imp: hp 70 -> 140 (hits to kill 4.4 -> 8.8)

                   before   after
fights to the end     608     608
stuck runs             0%      0%
gold left          26,966  26,798

new warning: monsters.json: forest_imp: hp 140: 8.8 hits to kill, rpg.toml asks for 4
```

今のブランチが`origin/main`から分かれた時点と比べます。コミットしていない修正も含みます。
次のワークフローは、結果を実行の概要ページに表示します。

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

コメントとして投稿するには、ジョブに書き込み権限を与えてください。フォークからのプルリクエストにはコメントできません。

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

## 設定

すべての設定に初期値があるので、`rpg.toml`は空でも動きます。

```toml
seed = 1
max_level = 50
regions = ["forest", "desert", "mine"]   # 数だけでもかまいません
monsters_per_region = 3                  # これにボスが1体加わります
damage = "subtract"                      # 攻撃 - 防御。"ratio"は 攻撃 * 100 / (100 + 防御)

[feel]
hits_to_kill = 4        # 同じレベルのモンスターを倒すまでの攻撃回数
hits_to_die = 10        # 何発受けると負けるか
fights_per_level = 12   # レベルアップに必要な戦闘回数
fights_per_item = 8     # 基本装備を1つ買うのに必要な戦闘回数

[hero]                  # レベル1の値と、1レベルごとに増える値
hp = [100, 12]
attack = [10, 2]
defense = [5, 1]
```

| 設定 | 内容 |
|---|---|
| `[attributes.str]` | 力などの能力値です。`start`、`per_level`と、1点で上がる数値 `gives = { attack = 1 }` を書きます |
| `[classes.warrior]` | 職業ごとの倍率です（`hp = 1.2`）。書かなければ職業はありません |
| `[slots]` | 装備枠と、その枠で上がる数値です。初期値は `weapon = "attack"`、`armor = "defense"` です |
| `[rarities]` | 等級ごとの倍率です。最初の等級は店、最後の等級はボス、その間は製作で手に入ります |
| `[fields.monsters]` | ファイルの項目名を変えます: `hp = "max_hp"` |
| `[words]` | 名前に使う単語の一覧です: `regions`、`monsters`、`bosses`、`materials` |
| `tree = "tree.toml"` | [skilltree-lab](https://github.com/remnantlab/skilltree-lab)の設定ファイルです。`tree.json`と`skills.json`も作ります |

## 作られるファイル

| ファイル | 内容 |
|---|---|
| `levels.json` | レベルごとの能力と、次のレベルまでの経験値 |
| `monsters.json` | 地域、レベル、戦闘の数値、経験値、お金、ドロップ |
| `items.json` | 装備、素材、薬 |
| `recipes.json` | レシピ |
| `shops.json` | 地域ごとの店 |
| `.rpgdata.json` | 最後に作った値です。手で直した値を見分けるために使います。**データと一緒にコミットしてください** |

記録はidで探し、名前が同じならidも変わりません。
`tree.json`は毎回作り直します。ツリーはツリーの設定ファイルで直してください。

## 検査する内容

| | |
|---|---|
| **エラー** | 存在しないアイテムを指している所 |
| | 足りない項目、数でない値、負の数、ありえない確率 |
| | 買うか、店の品から作って売るともうかるアイテム |
| | 自分自身を材料にするレシピ |
| | `levels.json`に足りないレベル |
| **警告** | 店、ドロップ、製作のどこからも入手できないアイテム |
| | 近くにモンスターがいないレベル |
| | `[feel]`から30%を超えて外れたモンスター、経験値、価格 |

バランスの警告は、基本装備の主人公1人とモンスター1体のダメージだけを比べます。スキル、パーティー、運は計算しません。最初から最後まで確かめるには`rpgdata sim`を使ってください。

## できないこと

完成したゲームではなく、骨組みを作ります。名前は単語をつなげたもので、戦闘は攻撃と防御だけを計算します。
`check`、`sim`、`diff`が読めるのは`gen`が作る形式だけです。ほかの形式のデータは読めません。

## ライセンス

MIT
