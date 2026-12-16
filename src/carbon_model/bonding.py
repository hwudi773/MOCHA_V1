"""Wafer-level pad-formation and placement-and-bonding carbon."""

from dataclasses import dataclass
import json
import math
from pathlib import Path

from carbon_model import spec

DEFAULT_PROCESS_PATH = Path(__file__).resolve().parents[2] / "parameters" / "bonding.json"


@dataclass(frozen=True)
class BondingProcess:
    placement_time_s: float
    bonding_time_s: float
    power_kw: float
    carbon_intensity_g_per_kwh: float
    pad_energy_kwh_per_cm2: float
    pad_sides: int
    pad_pitch_um: float
    pad_diameter_um: float
    dod_bonding_group: int
    wafer_batch_size: int

    def __post_init__(self):
        for key in ("placement_time_s", "bonding_time_s", "power_kw",
                    "carbon_intensity_g_per_kwh", "pad_energy_kwh_per_cm2"):
            value = getattr(self, key)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{key} must be finite and nonnegative.")
        for key in ("pad_pitch_um", "pad_diameter_um"):
            value = getattr(self, key)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{key} must be finite and positive.")
        if self.pad_diameter_um > self.pad_pitch_um:
            raise ValueError("Pad diameter must not exceed pad pitch.")
        for key in ("pad_sides", "dod_bonding_group", "wafer_batch_size"):
            value = getattr(self, key)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{key} must be a positive integer.")

    @classmethod
    def from_file(cls, path=DEFAULT_PROCESS_PATH):
        with Path(path).open(encoding="utf-8") as handle:
            return cls(**json.load(handle))

    def pad_carbon(self):
        """Pad-formation carbon per wafer, in g CO2e."""
        fill = (1.0 / (self.pad_pitch_um * 1e-3) ** 2) * math.pi * (
            (self.pad_diameter_um * 1e-3) / 2.0
        ) ** 2
        radius_mm = spec.wafer_diameter / 2.0 - spec.edge_loss
        wafer_area_cm2 = math.pi * radius_mm ** 2 / 100.0
        return (self.pad_sides * self.pad_energy_kwh_per_cm2 * fill
                * wafer_area_cm2 * self.carbon_intensity_g_per_kwh)

    def operation_components(self, flow, n_die):
        """Return (pad, placement-and-bonding) carbon in g CO2e before yield loss.

        DoD: individual die placement and group bonding.
        DoW: individual die placement and wafer-batch bonding.
        WoW: wafer-batch placement and bonding.
        """
        if type(n_die) is not int or n_die <= 0:
            raise ValueError("n_die must be a positive integer.")
        batch_count = (n_die + self.wafer_batch_size - 1) // self.wafer_batch_size
        if flow == "DoD":
            groups = (n_die + self.dod_bonding_group - 1) // self.dod_bonding_group
            duration = n_die * self.placement_time_s + groups * self.bonding_time_s
        elif flow == "DoW":
            duration = n_die * self.placement_time_s + batch_count * self.bonding_time_s
        elif flow == "WoW":
            duration = batch_count * (self.placement_time_s + self.bonding_time_s)
        else:
            raise ValueError(f"Unsupported bonding flow: {flow}")
        assembly = duration * self.power_kw / 3600.0 * self.carbon_intensity_g_per_kwh
        return self.pad_carbon(), assembly

    def operation_carbon(self, flow, n_die):
        """Wafer-level bonding-operation carbon, in g CO2e."""
        return sum(self.operation_components(flow, n_die))
