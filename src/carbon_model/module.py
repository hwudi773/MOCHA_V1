"""Die modules and die-to-die interface area."""


class Module:
    def __init__(self, name, node, area):
        self.name = name
        self.node = node
        self.area = area

    def __hash__(self) -> int:
        return hash((self.name, self.node, self.area))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Module):
            return NotImplemented
        return (self.name, self.node, self.area) == (other.name, other.node, other.area)

    def __str__(self):
        return "\n".join(f"{key}:{value}" for key, value in vars(self).items())


class D2D(Module):
    def __init__(self, name, node):
        # Unit D2D PHY area: 1 mm^2.
        super().__init__(name, node, 1)
