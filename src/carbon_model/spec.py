# Authors: Chen Bai and Xin Fan
"""Manufacturing-carbon and yield parameters."""

from configparser import ConfigParser
from pathlib import Path

DEFAULT_PARAMETER_PATH = Path(__file__).resolve().parents[2] / "parameters" / "parameter.ini"


def set_parameter_path(path):
    """Load process-wide parameters from an INI file.

    Call before constructing dies and packages.
    """
    config = ConfigParser()
    path = Path(path).expanduser().resolve()
    with path.open(encoding="utf-8") as handle:
        config.read_file(handle)

    nodes = [section for section in config.sections() if section.isdecimal()]
    values = {}
    for key in ("wafer_diameter", "scribe_lane", "edge_loss", "critical_level"):
        values[key] = config.getfloat("Manufacture", key)
    values["Defect_Density_Die"] = {
        node: config.getfloat(node, "defect_density") for node in nodes
    }
    values["Wafer_Yield"] = {
        node: config.getfloat(node, "wafer_yield", fallback=None) for node in nodes
    }
    values["Carbon_Wafer_Die"] = {
        node: config.getfloat(node, "wafer_carbon") for node in nodes
    }
    for section, suffix in (("FO", "rdl"), ("CoWoS", "cowos"), ("EMIB", "emib")):
        for key in ("defect_density", "wafer_yield", "critical_level", "bonding_yield"):
            values[f"{key}_{suffix}"] = config.getfloat(section, key)
        values[f"{suffix}_area_scale_factor"] = config.getfloat(section, "area_scale_factor")
    values["os_area_scale_factor"] = config.getfloat("OS", "area_scale_factor")
    values["bonding_yield_os"] = config.getfloat("OS", "bonding_yield")
    values["carbon_factor_os"] = config.getfloat("OS", "RE_carbon_factor")
    values["carbon_wafer_rdl"] = config.getfloat("FO", "wafer_carbon")
    # Both packages use the interposer wafer carbon stored in section 55.
    values["carbon_wafer_cowos"] = values["Carbon_Wafer_Die"]["55"]
    values["carbon_wafer_emib"] = values["Carbon_Wafer_Die"]["55"]
    values["c4_bump_carbon_factor"] = config.getfloat("OS", "bump_carbon_factor")
    values["u_bump_carbon_factor"] = config.getfloat("CoWoS", "bump_carbon_factor")
    values["emib_bump_carbon_factor"] = config.getfloat(
        "EMIB", "bump_carbon_factor", fallback=values["u_bump_carbon_factor"]
    )
    for flow in ("DoD", "DoW", "WoW"):
        key = flow.lower() + "_yield"
        values[key] = config.getfloat(flow, key)

    values["parameter_path"] = str(path)
    values["param"] = config
    globals().update(values)


set_parameter_path(DEFAULT_PARAMETER_PATH)
