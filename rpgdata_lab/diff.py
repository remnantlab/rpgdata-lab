"""What changed in the data since a branch or commit, and what that does to the game."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import tomllib
from dataclasses import replace
from pathlib import Path

from . import sim, store
from .check import TOLERANCE, check, measure
from .config import FIELDS, Config, ConfigError, parse

SHOWN = 30      # changed records listed for each file


class DiffError(store.StoreError):
    pass


def _git(folder: Path, *args: str) -> bytes:
    try:
        r = subprocess.run(["git", "-C", str(folder), *args], capture_output=True)
    except FileNotFoundError:
        raise DiffError("git is not installed") from None
    if r.returncode:
        raise DiffError(r.stderr.decode("utf-8", "replace").strip() or f"git {args[0]} failed")
    return r.stdout


def _files(folder: Path, base: str, names: list[str]) -> dict[str, bytes]:
    """The named files of a folder as they were at a commit; the ones it did not have are left out."""
    if not folder.is_dir():
        raise DiffError(f"{folder} is not a folder; `rpgdata gen` makes it")
    there = _git(folder, "ls-tree", "-z", "--name-only", base, "./").decode("utf-8", "replace").split("\0")
    return {n: _git(folder, "show", f"{base}:./{n}") for n in names if n in there}


def _before(ref: str, config: Path, folder: Path) -> tuple[Config, dict] | None:
    """The settings and data where HEAD left `ref`. None if there were none yet."""
    home = config.resolve().parent
    if ref.startswith("-"):
        raise DiffError(f"{ref!r} is not a branch or commit")
    _git(home, "rev-parse", "--git-dir")        # not a git folder: say so, instead of blaming the ref
    try:
        commit = _git(home, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").decode().strip()
    except DiffError:
        raise DiffError(f"git does not know {ref!r}; in CI, check out with fetch-depth: 0") from None
    try:
        base = _git(home, "merge-base", commit, "HEAD").decode().strip()
    except DiffError:
        raise DiffError(f"cannot find where this branch left {ref!r}; in CI, check out with fetch-depth: 0") from None
    settings = _files(home, base, [config.name])
    tables = _files(folder, base, [f"{k}.json" for k in FIELDS])
    if not settings or not tables:
        return None
    try:
        raw = tomllib.loads(settings[config.name].decode("utf-8-sig"))
        raw.pop("tree", None)       # its file may be gone by now, and nothing here reads it
        cfg = parse(raw)
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in tables.items():
                (Path(tmp) / name).write_bytes(body)
            try:
                return cfg, store.read_tables(Path(tmp), cfg.fields)
            except store.StoreError as e:
                raise ValueError(str(e).replace(tmp, "").lstrip("\\/")) from None
    except (ValueError, ConfigError) as e:      # a TOML or Unicode error is a ValueError
        raise _Unreadable(str(e)) from None


class _Unreadable(Exception):
    pass


def _value(v) -> str:
    text = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return text if len(text) <= 60 else text[:57] + "..."


def _plays(data: dict, cfg: Config) -> dict[tuple[str, str], dict[str, float]]:
    out: dict = {}
    for m in measure(data, cfg):
        out.setdefault((m.kind, m.id), {})[m.label] = m.got
    return out


def _moved(was: dict[str, float], now: dict[str, float]) -> list[str]:
    return [f"{label} {was[label]:.1f} -> {now[label]:.1f}" for label in now
            if label in was and f"{was[label]:.1f}" != f"{now[label]:.1f}"]


def _records(old: dict, new: dict, feel_old: dict, feel_new: dict, cfg: Config) -> dict[str, list[tuple[str, str]]]:
    """By file: (id, what changed)."""
    out: dict = {}
    for kind in FIELDS:
        was, now, lines = old.get(kind, {}), new.get(kind, {}), []
        names = cfg.fields.get(kind, {})
        for i in [*now, *(i for i in was if i not in now)]:
            if i not in was:
                lines.append((i, "added"))
            elif i not in now:
                lines.append((i, "removed"))
            elif was[i] != now[i]:
                parts = []
                for f in [*now[i], *(f for f in was[i] if f not in now[i])]:
                    a, b, f2 = was[i].get(f), now[i].get(f), names.get(f, f)
                    if f not in was[i]:
                        parts.append(f"{f2} added: {_value(b)}")
                    elif f not in now[i]:
                        parts.append(f"{f2} removed")
                    elif a != b:
                        parts.append(f"{f2} {_value(a)} -> {_value(b)}")
                felt = _moved(feel_old.get((kind, i), {}), feel_new.get((kind, i), {}))
                lines.append((i, ", ".join(parts) + (f" ({', '.join(felt)})" if felt else "")))
        if lines:
            out[kind] = lines
    return out


def _indirect(old: dict, new: dict, feel_old: dict, feel_new: dict) -> str | None:
    """Monsters nobody touched that play differently all the same."""
    far = []
    for i, m in new["monsters"].items():
        if old["monsters"].get(i) == m:
            was, now = feel_old.get(("monsters", i), {}), feel_new.get(("monsters", i), {})
            by = max((max(now[k] / was[k], was[k] / now[k]) for k in now if was.get(k) and now[k]), default=1)
            if by > 1 + TOLERANCE:
                far.append((by, i))
    if not far:
        return None
    _, worst = max(far)
    felt = ", ".join(_moved(feel_old["monsters", worst], feel_new["monsters", worst]))
    who = f"{worst} plays" if len(far) == 1 else f"{len(far)} monsters play"
    most = "" if len(far) == 1 else f", {worst} most of all"
    return f"{who} differently because of other changes{most} ({felt})"


def _compare_lines(old: list[str], new: list[str]) -> tuple[list[str], list[str]]:
    """(new, gone), where a line about the same record that only has other numbers counts as the same."""
    def key(line: str) -> str:
        file, record, *rest = line.split(": ", 2)
        return f"{file}: {record}: " + re.sub(r"\d[\d.,]*", "#", "".join(rest))
    was, now = {key(x) for x in old}, {key(x) for x in new}
    return [x for x in new if key(x) not in was], [x for x in old if key(x) not in now]


def _summary(old: list | None, new: list) -> list[list[str]]:
    """The playthrough before and after, as table rows."""
    def cells(res) -> dict[str, str]:
        if res is None:
            return {}
        of = f"{res.cls}: " if res.cls else ""
        fights, gold = res.fights(), res.gold()
        return {f"{of}fights to the end": f"{fights:,.0f}" if fights is not None else "-",
                f"{of}stuck runs": f"{sum(res.stuck.values()) / len(res.runs):.0%}",
                f"{of}gold left": f"{gold:,.0f}" if gold is not None else "-"}
    before = {k: v for r in old or [] for k, v in cells(r).items()}
    after = {k: v for r in new for k, v in cells(r).items()}
    if old is None:
        return [["", "now"], *([k, v] for k, v in after.items())]
    return [["", "before", "after"], *([k, before.get(k, "-"), after.get(k, "-")] for k in {**after, **before})]


def report(ref: str, config: Path, folder: Path, cfg: Config, markdown: bool) -> str:
    data = store.read_tables(folder, cfg.fields)
    notes: list[str] = []
    try:
        before = _before(ref, config, folder)
        if before is None:
            notes.append(f"There was no data at {ref} yet, so this is how it plays now.")
    except _Unreadable as e:
        before = None
        notes.append(f"The data at {ref} cannot be read ({e}), so this is how it plays now.")

    errors, warnings = check(data, cfg)
    if before is None:
        old_cfg, old, old_errors, old_warnings = None, {}, [], []
    else:
        old_cfg, old = before
        old_errors, old_warnings = check(old, old_cfg)
        same = replace(old_cfg, tree=None, fields={}) == replace(cfg, tree=None, fields={})
        if old == data and same:
            return _render([], {}, [f"Nothing changed since {ref}."], [], markdown)
        if not same:
            notes.append("The settings in rpg.toml changed.")

    sound = not errors and not old_errors and bool(data.get("monsters"))
    feel_new = _plays(data, cfg) if sound else {}
    feel_old = _plays(old, old_cfg) if sound and before else {}
    records = _records(old, data, feel_old, feel_new, cfg) if before else {}
    if sound and before:
        other = _indirect(old, data, feel_old, feel_new)
        if other:
            notes.append(other)
    rows: list = []
    if sound:
        rows = _summary(sim.play(old, old_cfg) if before and old.get("monsters") else None, sim.play(data, cfg))
    else:
        notes.append("Not played through, because the data has errors.")

    found = []
    for word, was, now in (("error", old_errors, errors), ("warning", old_warnings, warnings)):
        fresh, gone = _compare_lines(was, now)
        found += [f"new {word}: {x}" if before else f"{word}: {x}" for x in fresh]
        # Old warnings are only known to be gone if the new data was sound enough to look for them.
        found += [f"fixed: {x}" for x in gone if word == "error" or not errors]
    return _render(rows, records, notes, found, markdown)


def _safe(text: str) -> str:
    return re.sub(r"\s+", " ", text).replace("&", "&amp;").replace("<", "&lt;").replace("|", "\\|")


def _render(rows: list, records: dict, notes: list[str], found: list[str], markdown: bool) -> str:
    out: list[str] = []
    for kind, lines in records.items():
        more = f"... and {len(lines) - SHOWN} more" if len(lines) > SHOWN else ""
        if markdown:
            out += [f"#### {kind}.json", "", "| | |", "|---|---|", *(f"| {_safe(i)} | {_safe(t)} |" for i, t in lines[:SHOWN])]
            out += ([f"| {more} | |"] if more else []) + [""]
        else:
            out += [f"{kind}.json: {i}: {t}" for i, t in lines[:SHOWN]] + ([f"{kind}.json: {more}"] if more else []) + [""]
    if notes:
        out += [f"- {_safe(n)}" if markdown else n for n in notes] + [""]
    if rows:
        if markdown:
            out += ["| " + " | ".join(map(_safe, rows[0])) + " |", "|---" * len(rows[0]) + "|",
                    *("| " + " | ".join(map(_safe, r)) + " |" for r in rows[1:]), ""]
        else:
            out += [sim.table(rows), ""]
    if found:
        out += [f"- {_safe(x)}" if markdown else x for x in found[:SHOWN]]
        out += [f"... and {len(found) - SHOWN} more"] if len(found) > SHOWN else []
    body = "\n".join(out).strip()
    return f"### RPG data\n\n{body}" if markdown else body
