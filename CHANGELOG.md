# Changelog

## 0.2.0

- `rpgdata sim` plays the data through from level 1, many times, and tells where it gets stuck, drags or leaves gold over.
- `rpgdata diff` shows what changed since a branch or commit and what that does to the game, also as a table for a pull
  request.
- The first levels took up to twice the fights asked for. Monsters now give more XP early on, so `rpgdata gen` changes
  the XP values you have not edited.
- `rpgdata check` now fails when `levels.json` lacks a level.

## 0.1.0

First release. `rpgdata gen` writes monsters, items, drops, recipes and shops that follow a few settings, and keeps your
edits when you run it again; `rpgdata check` finds what an edit broke.
