"""Pinned inputs for the optional public PicoRV32 generation check."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
CORE = BENCH / "cores/picorv32/picorv32.v"
CONFIG = BENCH / "config/cores/picorv32.json"
PINS = {
    CORE: "0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622",
    CONFIG: "5d1ebde8a445dccafb619c42a8c10780b9bbcf96d79c13728da13091216d50d1",
    ROOT / "internal/memory.sv": "eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a",
    ROOT / "internal/verification_top.sv": "3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb",
    ROOT / "internal/soc_main.cpp": "335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d",
    Path("/usr/bin/verilator"): "d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9",
}
