"""Die and stack embodied carbon in g CO2e."""

import math
from typing import Dict, List, Literal

from carbon_model import spec
from carbon_model.bonding import BondingProcess
from carbon_model.module import D2D, Module


class Die:
    def __init__(self, name, type: Literal["logic", "dram"], node,
                 modules: Dict[Module, int], test_carbon):
        self.name = name
        self.type = type
        self.node = node
        self.modules = modules
        self.area = sum(module.area * num for module, num in modules.items())
        if not math.isfinite(self.area) or self.area <= 0:
            raise ValueError("Die area must be positive and finite.")
        self.test_carbon = test_carbon

    def __hash__(self):
        return hash((self.name, self.node, self.area))

    def __eq__(self, other):
        if not isinstance(other, Die):
            return NotImplemented
        return (self.name, self.node, self.area) == (other.name, other.node, other.area)

    def __str__(self):
        return "\n".join(f"{key}:{value}" for key, value in vars(self).items())

    def die_yield(self):
        """Defect-limited die yield multiplied by wafer yield."""
        wafer_yield = spec.Wafer_Yield.get(self.node)
        if wafer_yield is None or not 0 < wafer_yield <= 1:
            raise ValueError(f"Node {self.node} requires a wafer_yield in (0, 1].")
        defects = spec.Defect_Density_Die[self.node] / 100 * self.area
        return (1 + defects / spec.critical_level) ** (-spec.critical_level) * wafer_yield

    def N_KGD(self):
        return self.N_die_total() * self.die_yield()

    def N_die_total(self):
        """Gross dies per wafer, rounded down."""
        area = self.area + 2 * spec.scribe_lane * math.sqrt(self.area) + spec.scribe_lane ** 2
        count = math.pi * (spec.wafer_diameter / 2 - spec.edge_loss) ** 2 / area - math.pi * (
            spec.wafer_diameter - 2 * spec.edge_loss
        ) / math.sqrt(2 * area)
        return int(count)

    def carbon_raw_die(self):
        """Wafer carbon per die before yield loss."""
        return spec.Carbon_Wafer_Die[self.node] / self.N_die_total()

    def carbon_KGD(self):
        """Known-good-die carbon, including testing."""
        return spec.Carbon_Wafer_Die[self.node] / self.N_KGD() + self.test_carbon

    def carbon_defect(self):
        """Additional carbon from yield loss and testing."""
        return self.carbon_KGD() - self.carbon_raw_die()

    def carbon_RE(self):
        """Raw die carbon and additional carbon from yield loss and testing."""
        return self.carbon_raw_die(), self.carbon_defect()


class Chip:
    def __init__(self, name, dies: Dict[Die, int], area: float,
                 bond_type: Literal["DoD", "DoW", "WoW"], hb_yield=None, process=None):
        if bond_type not in ("DoD", "DoW", "WoW"):
            raise ValueError(f"Unsupported bonding flow: {bond_type}")
        if any(type(num) is not int or num <= 0 for num in dies.values()):
            raise ValueError("Die counts must be positive integers.")
        self.name = name
        self.dies = dies
        self.area = area
        self.bond_type = bond_type
        if hb_yield is None:
            hb_yield = getattr(spec, bond_type.lower() + "_yield")
        self.hb_yield = float(hb_yield)
        if isinstance(hb_yield, bool) or not 0 < self.hb_yield <= 1:
            raise ValueError("HB yield must be in (0, 1].")
        self.process = process if process is not None else BondingProcess.from_file()
        self.logic_dies = self.get_die_info("logic")
        self.dram_dies = self.get_die_info("dram")
        self.dies_list = self.logic_dies + self.dram_dies
        self.logic_die_num = len(self.logic_dies)
        self.dram_die_num = len(self.dram_dies)
        self.die_num = self.logic_die_num + self.dram_die_num
        if not self.logic_dies or not self.dram_dies:
            raise ValueError("The stack model requires both logic and DRAM dies.")
        self.N_logic = min(d.N_die_total() for d in self.logic_dies)
        self.N_dram = min(d.N_die_total() for d in self.dram_dies)
        self.N_min = min(self.N_logic, self.N_dram)
        if self.N_min <= 0:
            raise ValueError("The die geometry must fit at least one die per wafer.")
        self.logic_yields = [d.die_yield() for d in self.logic_dies]
        self.dram_yields = [d.die_yield() for d in self.dram_dies]
        self.logic_yield = min(self.logic_yields)
        self.dram_yield = min(self.dram_yields)

    def __hash__(self):
        return hash((self.name, self.area, type(self)))

    def __eq__(self, other):
        if type(self) is not type(other):
            return NotImplemented
        return self.name == other.name and self.area == other.area

    def __str__(self):
        return "\n".join(f"{key}:{value}" for key, value in vars(self).items())

    __repr__ = __str__

    def get_die_info(self, die_type="logic") -> List[Die]:
        dies = []
        for die, num in self.dies.items():
            if die.type == die_type:
                dies.extend([die] * num)
        return dies

    def carbon_raw_chip(self):
        """Combined logic and DRAM carbon per stack."""
        return sum(self.carbon_RE()[0:2])

    def carbon_defect(self):
        """Hybrid bonding and associated yield losses per stack."""
        return self.carbon_RE()[2]

    def carbon_RE(self):
        """Return logic, DRAM, hybrid bonding, and total carbon in g CO2e per stack."""
        interfaces = self.die_num - 1
        if self.bond_type == "DoD":
            operation = self.process.operation_carbon("DoD", self.N_min)
            bonding = operation * interfaces / self.N_min
            dram_kgd = sum(d.carbon_KGD() for d in self.dram_dies)
            logic_kgd = sum(d.carbon_KGD() for d in self.logic_dies)
            stack_yield = self.hb_yield ** interfaces
            logic = logic_kgd / stack_yield
            dram = dram_kgd / stack_yield
            total = (dram_kgd + logic_kgd + bonding) / stack_yield
        elif self.bond_type == "DoW":
            operation = self.process.operation_carbon("DoW", self.N_dram)
            dram_wafers = sum(spec.Carbon_Wafer_Die[d.node] for d in self.dram_dies)
            logic_wafers = sum(spec.Carbon_Wafer_Die[d.node] for d in self.logic_dies)
            dram_wafer = dram_wafers / self.dram_die_num
            stack = (dram_wafer + operation) / (self.N_dram * self.dram_yield)
            layer = (dram_wafer / self.dram_yield + operation) / self.N_dram
            for _ in range(self.dram_die_num - 1):
                stack = (stack + layer) / self.hb_yield

            # Charge silicon lost during DRAM stacking to the bonding term.
            final_yield = self.logic_yield * self.hb_yield ** self.logic_die_num
            logic_side = (logic_wafers + operation * self.logic_die_num) / self.N_logic
            total = (logic_side + stack) / final_yield
            logic = (logic_wafers / self.N_logic) / final_yield
            dram = dram_wafers / (final_yield * self.dram_yield * self.N_dram)
        else:
            operation = self.process.operation_carbon("WoW", self.N_min)
            wafers = sum(spec.Carbon_Wafer_Die[d.node] for d in self.dies_list)
            dram_wafers = sum(spec.Carbon_Wafer_Die[d.node] for d in self.dram_dies)
            logic_wafers = sum(spec.Carbon_Wafer_Die[d.node] for d in self.logic_dies)
            stack_yield = self.logic_yield * self.dram_yield * self.hb_yield ** interfaces
            total = (wafers + operation * interfaces) / self.N_min / stack_yield
            logic = (logic_wafers / self.N_min) / stack_yield
            dram = (dram_wafers / self.N_min) / stack_yield

        return logic, dram, total - logic - dram, total


class Chiplet(Chip):
    def __init__(self, name, dies, area, bond_type, D2D: D2D, hb_yield=None, process=None):
        super().__init__(name + "chiplet", dies, area, bond_type, hb_yield, process)
        self.D2DPHY = D2D
