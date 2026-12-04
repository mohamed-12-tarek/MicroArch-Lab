# owner: AI
"""AI Compiler: high-level code -> MicroArch assembly, checked by the simulator.

This package sits *on top of* the deterministic parser and simulator. It only
imports ``app.core.parser`` and ``app.core.pipeline`` (plus ``Processor`` to seed
inputs); it never modifies them.
"""
