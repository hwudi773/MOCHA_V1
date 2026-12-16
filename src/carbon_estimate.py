#!/usr/bin/env python3
"""Estimate package embodied carbon from an input configuration."""

import argparse
from configparser import Error as ConfigError
import csv
import json
from pathlib import Path
import sys

from carbon_model import spec
from carbon_model.bonding import BondingProcess, DEFAULT_PROCESS_PATH
from carbon_model.model import DEFAULT_ARCHITECTURES_PATH, evaluate, load_architectures

ROOT = Path(__file__).resolve().parents[1]


def load_config(path):
    with path.open(encoding="utf-8") as handle:
        config = json.load(handle)
    if not isinstance(config, dict):
        raise ValueError("Expected a JSON object for the run configuration.")
    allowed = {"architectures", "flows", "dram_layers", "hb_yield"}
    unknown = set(config) - allowed
    if unknown:
        raise ValueError("Unknown configuration fields: " + ", ".join(sorted(unknown)))
    for key in ("architectures", "flows"):
        names = config.get(key)
        if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
            raise ValueError(f"{key} must be a nonempty list of names.")
    return config


def write_csv(handle, rows):
    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", nargs="?", type=Path, default=ROOT / "examples" / "4hi.json",
                        help="Run configuration (default: examples/4hi.json)")
    parser.add_argument("--parameters", type=Path, default=spec.DEFAULT_PARAMETER_PATH,
                        help="Manufacturing parameters (INI)")
    parser.add_argument("--bonding", type=Path, default=DEFAULT_PROCESS_PATH,
                        help="Hybrid bonding parameters (JSON)")
    parser.add_argument("--architectures", type=Path, default=DEFAULT_ARCHITECTURES_PATH,
                        help="Architecture definitions (JSON)")
    parser.add_argument("--output", type=Path, help="CSV file (default: standard output)")
    args = parser.parse_args()

    try:
        config = load_config(args.config)
        spec.set_parameter_path(args.parameters)
        process = BondingProcess.from_file(args.bonding)
        architectures = load_architectures(args.architectures)
        layers = config.get("dram_layers", 4)
        hb_yield = config.get("hb_yield")
        rows = [
            evaluate(arch, flow, layers, hb_yield, architectures, process)
            for arch in config["architectures"]
            for flow in config["flows"]
        ]
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("w", newline="", encoding="utf-8") as handle:
                write_csv(handle, rows)
            print(f"Saved {len(rows)} configurations to {args.output}", file=sys.stderr)
        else:
            write_csv(sys.stdout, rows)
    except (ConfigError, OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
