
"""Per-cycle simulation history for the MicroArch Lab simulator."""

from copy import deepcopy
import re


class SimulationHistory:
    """Record independent snapshots of the processor after each cycle."""

    # Actual M4 PipelineState fields.
    # Lowercase alternatives are retained for compatibility with older tests.
    STAGE_FIELDS = {
        "IF": ("IF", "if_stage"),
        "ID": ("ID", "id_stage"),
        "EX": ("EX", "ex_stage"),
        "MEM": ("MEM", "mem_stage"),
        "WB": ("WB", "wb_stage"),
    }

    def __init__(self):
        self.history = []
        self.completed_instructions = 0

    @staticmethod
    def _get_value(obj, name, default=None):
        """Read a field from either an object or a dictionary."""
        if isinstance(obj, dict):
            return obj.get(name, default)
        return getattr(obj, name, default)

    @classmethod
    def _get_stage(cls, state, stage_name):
        """Read a stage using the real M4 name, with legacy fallback."""
        for field_name in cls.STAGE_FIELDS[stage_name]:
            value = cls._get_value(state, field_name)
            if value is not None:
                return value
        return None

    @classmethod
    def _snapshot_stage(cls, stage_slot, stalled=False):
        """Extract instruction information from one pipeline stage."""
        if stage_slot is None:
            return None

        instruction = cls._get_value(stage_slot, "instruction")

        if instruction is None:
            return None

        # Real M4 StageSlot has no 'stalled' field.
        # The ID slot is stalled when PipelineState.stall is True.
        slot_stalled = cls._get_value(
            stage_slot,
            "stalled",
            cls._get_value(stage_slot, "stall", False),
        )

        return {
            "instruction_id": cls._get_value(
                instruction, "instruction_id"
            ),
            "text": cls._get_value(instruction, "text", ""),
            "stalled": bool(stalled or slot_stalled),
        }

    @classmethod
    def _snapshot_stall(cls, state):
        """Convert M4's stall fields into the API's stall structure."""
        stall = cls._get_value(state, "stall", False)

        # No stall occurred in this cycle.
        if stall is None or stall is False:
            return None

        # Support older mock states where stall is already a dictionary.
        if isinstance(stall, dict):
            return {
                "instruction_id": stall.get("instruction_id"),
                "register": stall.get(
                    "register",
                    stall.get("register_name"),
                ),
                "reason": stall.get("reason", ""),
            }

        # Support older mock states where stall is a string.
        if isinstance(stall, str):
            return {
                "instruction_id": None,
                "register": None,
                "reason": stall,
            }

        # Actual M4 interface: stall is bool and stall_reason is str.
        id_stage = cls._get_stage(state, "ID")
        instruction = cls._get_value(id_stage, "instruction")
        instruction_id = cls._get_value(
            instruction, "instruction_id"
        )

        reason = cls._get_value(state, "stall_reason", "") or ""

        # Extract R1, R2, ... from messages such as:
        # "Load-use hazard on R2: instruction 1 ..."
        match = re.search(r"\bR\d+\b", reason, re.IGNORECASE)
        register = match.group(0).upper() if match else None

        return {
            "instruction_id": instruction_id,
            "register": register,
            "reason": reason,
        }

    def record(self, state, processor):
        """Record one independent snapshot of a simulation cycle."""
        cycle_number = len(self.history) + 1

        state_stalled = bool(
            self._get_value(state, "stall", False)
        )

        stages = {
            stage_name: self._snapshot_stage(
                self._get_stage(state, stage_name),
                stalled=(stage_name == "ID" and state_stalled),
            )
            for stage_name in self.STAGE_FIELDS
        }

        # Count an instruction when it reaches WB.
        wb_stage = self._get_stage(state, "WB")
        wb_instruction = self._get_value(wb_stage, "instruction")

        if wb_instruction is not None:
            self.completed_instructions += 1

        processor_snapshot = processor.snapshot()

        snapshot = {
            "cycle": cycle_number,
            "stages": stages,
            "forwards": deepcopy(
                self._get_value(state, "forwards", []) or []
            ),
            "registers": deepcopy(processor_snapshot["registers"]),
            "memory": deepcopy(processor_snapshot["memory"]),
            "completed": self.completed_instructions,
            "stall": deepcopy(self._snapshot_stall(state)),
            "branch": deepcopy(self._get_value(state, "branch", None)),
            "flushed": deepcopy(self._get_value(state, "flushed", []) or []),
        }

        self.history.append(snapshot)

        return deepcopy(snapshot)

    def get_history(self):
        """Return an independent copy of all recorded snapshots."""
        return deepcopy(self.history)

    def total_cycles(self):
        """Return the number of recorded cycles."""
        return len(self.history)
