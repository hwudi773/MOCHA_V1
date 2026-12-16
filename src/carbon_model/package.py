# Authors: Chen Bai and Xin Fan
"""Substrate, interposer, and package assembly carbon in g CO2e."""

from abc import ABC, abstractmethod
import math
from typing import Dict, Tuple

from carbon_model import spec
from carbon_model.chip_3d import Chip
from carbon_model.module import Module


class Package(ABC):
    def __init__(self, name, chips: Dict[Chip, int]):
        self.name = name
        self.chips: Dict[Chip, int] = chips

    def __hash__(self) -> int:
        return hash((self.name, self.area(), type(self)))

    def __eq__(self, other: object) -> bool:
        if type(self) is not type(other):
            return NotImplemented
        return self.name == other.name and self.area() == other.area()

    def __str__(self):
        return "\n".join(f"{key}:{value}" for key, value in vars(self).items())

    def chip_num(self):
        return sum(self.chips.values())

    def total_module_area(self):
        """Combined chip area, in mm^2."""
        return sum(chip.area * num for chip, num in self.chips.items())

    @abstractmethod
    def interposer_area(self):
        """Interposer or redistribution-layer area, in mm^2."""

    @abstractmethod
    def area(self):
        """Organic-substrate area, in mm^2."""

    def module_count(self, module: Module):
        """Number of instances of a module in the package."""
        count = 0
        for chip, cnum in self.chips.items():
            for die, dnum in chip.dies.items():
                if module in die.modules:
                    count += die.modules[module] * dnum * cnum
        return count

    @abstractmethod
    def carbon_raw_package(self):
        """Package carbon before yield loss, in g CO2e."""

    def carbon_chips(self):
        return sum(self.carbon_RE()[:2])

    def carbon_package(self):
        return sum(self.carbon_RE()[2:])

    @abstractmethod
    def carbon_RE(self) -> Tuple[float, float, float, float, float]:
        """Return chip, bonding, package, package loss, and discarded chip carbon."""

    def carbon_total_system(self):
        components = self.carbon_RE()
        return sum(components[:2]) + sum(components[2:])


class OS(Package):
    def __init__(self, name, chips, chip_area):
        super().__init__(name, chips)
        self.chip_area = chip_area

    def interposer_area(self):
        raise AttributeError("Organic substrate packages have no interposer.")

    def area(self):
        return self.chip_area * spec.os_area_scale_factor

    def carbon_raw_package(self):
        # Larger multi-chip packages require more substrate layers.
        if self.chip_num() == 1:
            factor = 1
        elif self.area() > 30 * 30:
            factor = 2
        elif self.area() > 17 * 17:
            factor = 1.75
        else:
            factor = 1.5
        return self.area() * spec.carbon_factor_os * factor

    def carbon_RE(self):
        carbon_raw_chips = 0
        carbon_defect_chips = 0
        for chip, num in self.chips.items():
            logic, dram, hb, _ = chip.carbon_RE()
            bumps = chip.area * spec.c4_bump_carbon_factor
            carbon_raw_chips += (logic + dram + bumps) * num
            carbon_defect_chips += hb * num

        package = self.carbon_raw_package()
        losses = 1 / spec.bonding_yield_os ** self.chip_num() - 1
        wasted_chips = (carbon_raw_chips + carbon_defect_chips) * losses
        return carbon_raw_chips, carbon_defect_chips, package, package * losses, wasted_chips

    def carbon_total_system(self):
        return sum(self.carbon_RE())


class Advanced(Package):
    def __init__(self,
                 name: str,
                 chips: Dict[Chip, int],
                 wafer_carbon: float,
                 wafer_yield: float,
                 defect_density: float,
                 critical_level: int,
                 bonding_yield: float,
                 area_scale_factor: float,
                 chip_last=1):
        super().__init__(name, chips)

        self.wafer_carbon = wafer_carbon
        self.wafer_yield = wafer_yield
        self.defect_density = defect_density
        self.critical_level = critical_level
        self.bonding_yield = bonding_yield
        self.area_scale_factor = area_scale_factor
        if chip_last not in (0, 1):
            raise ValueError("chip_last must be 0 or 1.")
        self.chip_last = chip_last
        self.bump_carbon_factor = spec.u_bump_carbon_factor

    def interposer_area(self):
        return self.total_module_area() * self.area_scale_factor

    def area(self):
        return self.interposer_area() * spec.os_area_scale_factor

    def package_yield(self):
        defects = self.defect_density / 100 * self.interposer_area()
        return (1 + defects / self.critical_level) ** (-self.critical_level) * self.wafer_yield

    def N_package_total(self):
        footprint = self.interposer_area()
        area = footprint + 2 * spec.scribe_lane * math.sqrt(footprint) + spec.scribe_lane ** 2
        diameter = spec.wafer_diameter - 2 * spec.edge_loss
        count = math.pi * (diameter / 2) ** 2 / area - math.pi * diameter / math.sqrt(2 * area)
        if count <= 0:
            raise ValueError("Interposer area exceeds the available wafer area.")
        return count

    def carbon_interposer(self):
        bumps = self.interposer_area() * spec.c4_bump_carbon_factor
        return self.wafer_carbon / self.N_package_total() + bumps

    def carbon_substrate(self):
        return self.area() * spec.carbon_factor_os

    def carbon_raw_package(self):
        return self.carbon_interposer() + self.carbon_substrate()

    def carbon_RE(self):
        carbon_raw_chips = 0
        carbon_defect_chips = 0
        for chip, num in self.chips.items():
            logic, dram, hb, _ = chip.carbon_RE()
            carbon_raw_chips += (logic + dram) * num + chip.area * self.bump_carbon_factor
            carbon_defect_chips += hb * num

        interposer = self.carbon_interposer()
        substrate = self.carbon_substrate()
        interposer_yield = self.package_yield()
        substrate_yield = spec.bonding_yield_os
        if self.chip_last:
            # Only qualified interposers receive chips in a chip-last process.
            attach_yield = self.bonding_yield ** self.chip_num()
            chip_yield = attach_yield * substrate_yield
            interposer_yield *= attach_yield
        else:
            chip_yield = interposer_yield * substrate_yield

        package_loss = interposer * (1 / (interposer_yield * substrate_yield) - 1)
        package_loss += substrate * (1 / substrate_yield - 1)
        wasted_chips = (carbon_raw_chips + carbon_defect_chips) * (1 / chip_yield - 1)
        return carbon_raw_chips, carbon_defect_chips, interposer + substrate, package_loss, wasted_chips


class FO(Advanced):
    def __init__(self, name, chips, chip_last=1):
        super().__init__(
            name, chips, spec.carbon_wafer_rdl, spec.wafer_yield_rdl,
            spec.defect_density_rdl, spec.critical_level_rdl, spec.bonding_yield_rdl,
            spec.rdl_area_scale_factor, chip_last,
        )


class CoWoS(Advanced):
    def __init__(self, name, chips, interposer_area, chip_area):
        super().__init__(
            name, chips, spec.carbon_wafer_cowos, spec.wafer_yield_cowos,
            spec.defect_density_cowos, spec.critical_level_cowos, spec.bonding_yield_cowos,
            spec.cowos_area_scale_factor,
        )
        self.cowos_area = interposer_area
        self.chip_area = chip_area

    def interposer_area(self):
        return self.cowos_area

    def area(self):
        return self.chip_area * spec.os_area_scale_factor


class EMIB(Advanced):
    def __init__(self, name, chips, interposer_area, chip_area):
        super().__init__(
            name, chips, spec.carbon_wafer_emib, spec.wafer_yield_emib,
            spec.defect_density_emib, spec.critical_level_emib, spec.bonding_yield_emib,
            spec.emib_area_scale_factor,
        )
        self.bump_carbon_factor = spec.emib_bump_carbon_factor
        self.emib_area = interposer_area
        self.chip_area = chip_area

    def interposer_area(self):
        return self.emib_area

    def area(self):
        return self.chip_area * spec.os_area_scale_factor
