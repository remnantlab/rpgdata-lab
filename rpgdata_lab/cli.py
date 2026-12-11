"""rpgdata init | gen | check | sim | diff"""
from __future__ import annotations

import argparse
import contextlib
import importlib.metadata
import io
import sys
import tempfile
from pathlib import Path

from . import diff, sim, store
from .check import check
from .config import TEMPLATE, Config, ConfigError, load
from .generate import generate


def _tree(cfg: Config) -> tuple[dict, dict[str, str]]:
    """(skills, files to write) from a skilltree-lab settings file."""
    from skilltree_lab.cli import main as skilltree
    with tempfile.TemporaryDirectory() as tmp:
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                skilltree(["gen", str(cfg.tree), "-o", tmp])
        except (ValueError, TypeError, KeyError) as e:      # skilltree-lab stops cleanly only for some bad settings
            raise ConfigError(f"{cfg.tree}: {e!r}") from None
        files = {n: (Path(tmp) / n).read_text(encoding="utf-8") for n in ("tree.json", "tree.svg")}
        nodes = store.read_json(Path(tmp) / "tree.json")["nodes"]
    skills = {n["label"]: {"name": n["label"], "tier": n["tier"], "cost": n["cost"],
                           "power": round(1 + 0.2 * n["tier"], 2)} for n in nodes}
    return skills, files


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(prog="rpgdata", description="Generate RPG data, check it after you edit it, and play it through.")
    ap.add_argument("--version", action="version", version=f"rpgdata {importlib.metadata.version('rpgdata-lab')}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("init", help="write a settings file")
    g = sub.add_parser("gen", help="write the data, keeping your edits")
    c = sub.add_parser("check", help="look for mistakes in the data")
    s = sub.add_parser("sim", help="play the data through and see where it gets stuck")
    d = sub.add_parser("diff", help="show what changed since a git branch or commit")
    d.add_argument("ref", help="branch or commit, such as origin/main")
    d.add_argument("--markdown", action="store_true", help="write it for a GitHub page")
    s.add_argument("--strict", action="store_true", help="fail when a run gets stuck")
    for p in (n, g, c, s, d):
        p.add_argument("config", nargs="?", default="rpg.toml", type=Path, help="settings file (default: rpg.toml)")
    for p in (g, c, s, d):
        p.add_argument("--data", type=Path, help="data folder (default: data, next to the settings file)")
    g.add_argument("--csv", action="store_true", help="also write each file as CSV")
    g.add_argument("--fresh", action="store_true", help="throw away every hand edit")
    c.add_argument("--strict", action="store_true", help="fail on warnings too")
    a = ap.parse_args(argv)
    try:
        return {"init": _init, "gen": _gen, "check": _check, "sim": _sim, "diff": _diff}[a.cmd](a)
    except (ConfigError, store.StoreError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


def _init(a) -> int:
    try:
        with open(a.config, "x", encoding="utf-8", newline="\n") as f:
            f.write(TEMPLATE)
    except FileExistsError:
        raise ConfigError(f"{a.config} is already there") from None
    print(f"wrote {a.config}; next: rpgdata gen")
    return 0


def _gen(a) -> int:
    cfg, folder = load(a.config), a.data or a.config.parent / "data"
    data, files = generate(cfg), {}
    if cfg.tree:
        data["skills"], files = _tree(cfg)
    for note in store.save(folder, data, cfg.fields, a.fresh):
        print(note)
    for name, text in files.items():
        store.write_text(folder / name, text)
    if a.csv:
        store.write_csv(folder)
    print(", ".join(f"{len(store.read_json(folder / f'{k}.json'))} {k}" for k in data) + f" -> {folder}")
    return 0


def _check(a) -> int:
    cfg, folder = load(a.config), a.data or a.config.parent / "data"
    errors, warnings = check(store.read_tables(folder, cfg.fields), cfg)
    for line in errors:
        print(f"error: {line}")
    for line in warnings:
        print(f"warning: {line}")
    print(f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors or (a.strict and warnings) else 0


def _sim(a) -> int:
    cfg, folder = load(a.config), a.data or a.config.parent / "data"
    data = store.read_tables(folder, cfg.fields)
    errors, _ = check(data, cfg)
    if not errors and not data["monsters"]:
        errors = ["monsters.json: no monsters to fight"]
    for line in errors:
        print(f"error: {line}")
    if errors:
        return 1
    results = sim.play(data, cfg)
    print(sim.report(results, cfg))
    return 1 if a.strict and any(r.stuck for r in results) else 0


def _diff(a) -> int:
    cfg, folder = load(a.config), a.data or a.config.parent / "data"
    text = diff.report(a.ref, a.config, folder, cfg, a.markdown)
    if a.markdown and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")        # it goes into a file that GitHub reads as UTF-8
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
