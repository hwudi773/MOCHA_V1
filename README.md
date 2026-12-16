# MOCHA

MOCHA estimates the embodied carbon of hybrid-bonded LLM accelerators.
Manufacturing parameters follow AccelStack (Bai et al., ICCAD 2025).

## Usage

Requires Python 3.8 or later and uses only the standard library.

```sh
python3 src/carbon_estimate.py examples/4hi.json --output outputs/4hi.csv
```

`examples/4hi.json` configures a 4-Hi (4-layer) 3D-Stacked DRAM across four package designs under DoD, DoW, and WoW stacking. The output CSV reports embodied carbon breakdown in g CO₂e for logic, DRAM, hybrid bonding, planar packaging.

## Structure

```text
mocha_v1/
├── src/
│   ├── carbon_estimate.py       # Command-line entry point
│   └── carbon_model/
│       ├── __init__.py
│       ├── bonding.py          # Pad and placement-and-bonding carbon
│       ├── chip_3d.py          # Die yield and DoD/DoW/WoW stack equations
│       ├── model.py            # Architecture construction and package totals
│       ├── module.py           # Die-module area definitions
│       ├── package.py          # OS, fan-out, CoWoS, and EMIB package models
│       └── spec.py             # Manufacturing-parameter loader
├── parameters/
│   ├── parameter.ini           # Wafer carbon, geometry, and manufacturing yields
│   ├── bonding.json            # Hybrid-bonding process parameters
│   └── architectures.json      # Die areas, stack counts, and package geometries
├── examples/
│   └── 4hi.json                # Baseline input: four architectures, three flows
├── requirements.txt
├── LICENSE
└── README.md
```

[MIT License](LICENSE)
