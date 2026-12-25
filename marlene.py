#!/usr/bin/env python3
"""Run BR-MARLENE and BRPW-MARLENE on labels-first ARFF streams."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

from cli.evaluate import evaluate
from cli.setup import CACHE, ROOT, YEAST, build, digest, fetch


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("test", help="check the learner, data boundary and evaluation")
    for name, help_text in [("demo", "bundled example"), ("yeast", "public Yeast dataset"),
                            ("run", "your own labels-first ARFF")]:
        p = commands.add_parser(name, help=help_text)
        if name == "run":
            p.add_argument("target", type=Path)
            p.add_argument("--labels", type=int, help="number of leading labels (default: ARFF -C)")
        p.add_argument("--source", action="append", type=Path, default=[], help="source ARFF, repeatable")
        p.add_argument("--method", choices=["br", "brpw", "both"], default="both")
        p.add_argument("--seed", type=int, default=1, help="first seed (default: 1)")
        p.add_argument("--runs", type=int, default=1, help="consecutive seeds per method")
        p.add_argument("--warmup", type=int, help="skip this many rows when scoring")
        p.add_argument("--window", type=int, help="maximum number of scored rows per window")
        p.add_argument("--drift", choices=["none", "ddm"], default="none", help="automatic detection")
        p.add_argument("--reset", action="append", default=[], metavar="ROW:I,J",
                       help="reset before learning from target row ROW (1-based rows and labels)")
        p.add_argument("--out", type=Path, help="new output directory (default: results/<time>)")
    args = parser.parse_args()
    if args.command != "test":
        if args.seed < 1 or args.runs < 1 or args.seed + args.runs - 1 > 2147483647:
            parser.error("Seeds must be positive 32-bit integers and --runs must be positive.")
        if getattr(args, "labels", None) is not None and args.labels < 1:
            parser.error("--labels must be positive.")
        if (args.window is not None and args.window < 1) or (args.warmup is not None and args.warmup < 0):
            parser.error("Use a positive window and a non-negative warmup.")
        if args.drift != "none" and args.reset:
            parser.error("Use either --drift ddm or --reset.")
        if any(not re.fullmatch(r"[1-9][0-9]*:[1-9][0-9]*(,[1-9][0-9]*)*", x) for x in args.reset):
            parser.error("Reset syntax is --reset ROW:I,J with 1-based indices.")
    return args


def save_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def run_one(java, args, target, method, seed, out):
    name = f"{method}-{seed}.csv"
    temporary = out / (name + ".part")
    cmd = java + ["marlene4.cli.RunStream", str(target), str(temporary), method, str(seed),
                  str(getattr(args, "labels", None) or 0), args.drift, ";".join(args.reset)]
    started = time.monotonic()
    print(f"Running {method.upper()} with seed {seed} ...", flush=True)
    try:
        result = subprocess.run(cmd + list(map(str, args.source)), check=True, stdout=subprocess.PIPE, text=True)
        n, labels, source_rows = map(int, result.stdout.strip().split(","))
        skip = n // 20 + 1 if args.warmup is None else args.warmup
        window = max(1, n // 10) if args.window is None else args.window
        scores = evaluate(temporary, n, labels, skip, window)
        temporary.replace(out / name)
    finally:
        temporary.unlink(missing_ok=True)
    return dict(method=method, seed=seed, target_rows=n, source_rows=source_rows, labels=labels,
                warmup=skip, window=window, scored=n-skip, **scores,
                seconds=round(time.monotonic()-started, 3), predictions=name)


def run(java, args):
    if args.command == "demo":
        target = ROOT / "examples" / "target.arff"
    elif args.command == "yeast":
        target = fetch(*YEAST)
    else:
        target = args.target
    streams = [dict(file=f.name, sha256=digest(f)) for f in [target] + args.source]
    if len({s["sha256"] for s in streams}) != len(streams):
        raise ValueError("Target and source files must be distinct. Check for repeated streams.")
    out = args.out or Path("results") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    if out.exists():
        raise ValueError(f"{out} already exists. Pick a new --out directory or omit --out.")
    out.mkdir(parents=True)
    print(f"Results: {out.resolve()}", flush=True)
    config = dict(target=streams[0], sources=streams[1:], options=vars(args))
    with (out / "config.json").open("w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, default=str)
    methods = ["br", "brpw"] if args.method == "both" else [args.method]
    runs = []
    for seed in range(args.seed, args.seed + args.runs):
        for method in methods:
            runs.append(run_one(java, args, target, method, seed, out))
            save_csv(out / "runs.csv", runs)
    summary = []
    print("Method   Runs     Macro     Micro        LS")
    for method in methods:
        group = [r for r in runs if r["method"] == method]
        avg = {k: statistics.fmean(r[k] for r in group) for k in ("macro", "micro", "ls")}
        summary.append(dict(method=method, runs=len(group), **avg))
        print(f"{method.upper():<8} {len(group):>4} {avg['macro']:9.6f} {avg['micro']:9.6f} {avg['ls']:9.6f}")
    save_csv(out / "summary.csv", summary)


def main():
    args = arguments()
    CACHE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as work:
        java = build(Path(work), tests=args.command == "test")
        if args.command == "test":
            from cli.check import check
            check(java, Path(work))
        else:
            run(java, args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        message = f"{e.cmd[0]} exited with status {e.returncode}" if isinstance(e, subprocess.CalledProcessError) else str(e)
        sys.exit(f"Error: {message}")
