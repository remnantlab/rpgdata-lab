"""The data folder: reading, writing, and keeping hand edits across runs."""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path

from .config import FIELDS

STATE = ".rpgdata.json"     # what the last run generated, so the next one can tell which values are hand edits


class StoreError(Exception):
    pass


def _no_twins(pairs: list) -> dict:
    out = dict(pairs)
    if len(out) != len(pairs):
        seen: set = set()
        twin = next(k for k, _ in pairs if k in seen or seen.add(k))
        raise ValueError(f"{twin!r} is there twice")
    return out


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_no_twins)
    except (ValueError, RecursionError) as e:
        raise StoreError(f"{path}: {e}") from None


def write_text(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def write_json(path: Path, value) -> None:
    write_text(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def rename(table: dict, names: dict) -> dict:
    return {i: {names.get(f, f): v for f, v in r.items()} for i, r in table.items()}


def read_tables(folder: Path, fields: dict) -> dict[str, dict]:
    """Every data file in the folder, under the built-in field names."""
    out = {}
    for kind in FIELDS:
        path = folder / f"{kind}.json"
        if path.exists():
            table = read_json(path)
            if not isinstance(table, dict) or not all(isinstance(r, dict) for r in table.values()):
                raise StoreError(f"{path}: must hold records by id")
            out[kind] = rename(table, {new: old for old, new in fields.get(kind, {}).items()})
    return out


def merge(last: dict, disk: dict, new: dict) -> tuple[dict, list[str]]:
    """One file: the new records with every hand edit kept. Also the edited records the settings no longer make."""
    out, orphans = {}, []
    for i, fresh in new.items():
        if i not in disk:
            if i not in last:
                out[i] = fresh
        elif i not in last:
            out[i] = disk[i]
        else:
            out[i] = _merge_record(last[i], disk[i], fresh)
    for i, mine in disk.items():
        if i not in new and (i not in last or mine != last[i]):
            out[i] = mine
            if i in last:
                orphans.append(i)
    return out, orphans


def _merge_record(last: dict, disk: dict, new: dict) -> dict:
    out = {}
    for f in [*new, *(f for f in disk if f not in new)]:
        if f in disk and (f not in last or disk[f] != last[f]):
            out[f] = disk[f]
        elif f in new and (f in disk or f not in last):
            out[f] = new[f]
    return out


def edits(last: dict[str, dict], disk: dict[str, dict]) -> list[str]:
    """Every hand edit, as one line of text each."""
    out = []
    for kind, table in disk.items():
        was = last.get(kind, {})
        out += [f"{kind}.json: {i}: added by hand" for i in table if i not in was]
        out += [f"{kind}.json: {i}: removed by hand" for i in was if i not in table]
        out += [f"{kind}.json: {i}: {f} changed by hand" for i in table if i in was
                for f in sorted({*table[i], *was[i]}) if (f in table[i], table[i].get(f)) != (f in was[i], was[i].get(f))]
    return out


def save(folder: Path, new: dict[str, dict], fields: dict, fresh: bool = False) -> list[str]:
    """Write the generated tables over the folder. Returns what the user should know."""
    state_path, notes = folder / STATE, []
    here = [k for k in FIELDS if (folder / f"{k}.json").exists()]
    last: dict[str, dict] = {}
    disk: dict[str, dict] = {}
    try:
        if state_path.exists():
            state = read_json(state_path)
            try:
                last, was = state["data"], state["fields"]
                if not all(isinstance(r, dict) for t in last.values() for r in t.values()):
                    raise TypeError
                disk = read_tables(folder, was)
            except (KeyError, TypeError, AttributeError):
                raise StoreError(f"{state_path}: not a file rpgdata wrote") from None
            gone = [k for k in last if k not in here and k in new]
            if gone:
                raise StoreError(f"{folder / (gone[0] + '.json')} is missing; put it back, or start over with --fresh")
        elif here:
            raise StoreError(f"{folder} has {here[0]}.json but no {STATE}, so hand edits cannot be told apart; "
                             "move the data away, or start over with --fresh")
    except StoreError as e:
        if not fresh:
            raise
        notes.append(f"replaced without comparing: {e}")
        last, disk = {}, {}

    if fresh:
        notes += [f"lost: {line}" for line in edits(last, disk)]
        merged = new
    else:
        merged = {}
        for kind, table in new.items():
            merged[kind], orphans = merge(last.get(kind, {}), disk.get(kind, {}), table)
            notes += [f"{kind}.json: {i}: no longer in the settings, kept because it was edited" for i in orphans]

    folder.mkdir(parents=True, exist_ok=True)
    for kind, table in merged.items():
        write_json(folder / f"{kind}.json", rename(table, fields.get(kind, {})))
    # Records removed by hand stay on file, so they do not return when the settings drop them and make them again.
    state = {k: dict(t) for k, t in last.items() if k not in new}
    for kind, table in new.items():
        removed = {} if fresh else {i: r for i, r in last.get(kind, {}).items() if i not in disk.get(kind, {})}
        state[kind] = {**removed, **table}
    write_json(state_path, {"fields": fields, "data": state})
    return notes


def write_csv(folder: Path) -> None:
    for kind in FIELDS:
        path = folder / f"{kind}.json"
        if not path.exists():
            continue
        table = read_json(path)
        columns = list(dict.fromkeys(f for r in table.values() for f in r))
        # utf-8-sig: Excel reads a plain UTF-8 CSV in the system's own encoding.
        with open(folder / f"{kind}.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", *columns])
            for i, r in table.items():
                w.writerow([i, *(json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict, bool)) else v
                                 for v in (r.get(c, "") for c in columns))])
