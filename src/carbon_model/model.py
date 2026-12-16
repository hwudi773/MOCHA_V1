"""Architecture construction and package-level carbon calculation."""

import json
from pathlib import Path

from carbon_model import package
from carbon_model.chip_3d import Chip, Die
from carbon_model.module import Module

DEFAULT_ARCHITECTURES_PATH = Path(__file__).resolve().parents[2] / "parameters" / "architectures.json"


def load_architectures(path=DEFAULT_ARCHITECTURES_PATH):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def build_package(architecture, flow, dram_layers=4, hb_yield=None,
                  architectures=None, process=None):
    """Construct a package with one logic die and dram_layers DRAM dies per stack."""
    if type(dram_layers) is not int or dram_layers <= 0:
        raise ValueError("dram_layers must be a positive integer.")
    configs = load_architectures() if architectures is None else architectures
    if architecture not in configs:
        raise ValueError(f"Unknown architecture: {architecture}")
    cfg = configs[architecture]
    dies = {}
    for kind, number in (("logic", 1), ("dram", dram_layers)):
        node = cfg[f"{kind}_node"]
        area = cfg[f"{kind}_area_mm2"]
        die = Die(f"{kind} die", kind, node, {Module(f"{kind} module", node, area): 1},
                  cfg[f"{kind}_test_carbon_g"])
        dies[die] = number
    stack = Chip(architecture, dies, cfg["stack_area_mm2"], flow, hb_yield, process)
    n_stacks = cfg["stacks_per_package"]
    if type(n_stacks) is not int or n_stacks <= 0:
        raise ValueError("stacks_per_package must be a positive integer.")
    chips = {stack: n_stacks}
    if cfg["package_type"] == "OS":
        pkg = package.OS(architecture, chips, cfg["package_chip_area_mm2"])
    elif cfg["package_type"] in ("CoWoS", "EMIB"):
        cls = getattr(package, cfg["package_type"])
        pkg = cls(architecture, chips, cfg["interposer_area_mm2"], cfg["package_chip_area_mm2"])
    else:
        raise ValueError(f"Unsupported package type: {cfg['package_type']}")
    return n_stacks, stack, pkg


def evaluate(architecture, flow="DoW", dram_layers=4, hb_yield=None,
             architectures=None, process=None):
    """Carbon components per qualified package, in g CO2e.

    Planar carbon includes the substrate, interposer, bumps, and stacks
    discarded during package assembly.
    """
    n_stacks, stack, pkg = build_package(
        architecture, flow, dram_layers, hb_yield, architectures, process
    )
    logic, dram, hb, stack_total = stack.carbon_RE()
    total = pkg.carbon_total_system()
    return {
        "architecture": architecture,
        "dram_layers": dram_layers,
        "flow": flow,
        "hb_yield": stack.hb_yield,
        "logic_g": logic * n_stacks,
        "dram_g": dram * n_stacks,
        "hb_g": hb * n_stacks,
        "planar_g": total - stack_total * n_stacks,
        "total_g": total,
    }
