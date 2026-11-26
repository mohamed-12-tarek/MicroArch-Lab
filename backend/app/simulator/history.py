# owner: M5
# SimulationHistory snapshots (D6)


"""Per-cycle simulation history for the MicroArch Lab simulator."""

from copy import deepcopy


class SimulationHistory:
    """Record independent snapshots of the processor after each cycle."""

    STAGE_FIELDS = {
        "IF": "if_stage",
        "ID": "id_stage",
        "EX": "ex_stage",
        "MEM": "mem_stage",
        "WB": "wb_stage",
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
    def _snapshot_stage(cls, stage_slot):
        """Extract the instruction information from one pipeline stage."""
        if stage_slot is None:
            return None

        instruction = cls._get_value(stage_slot, "instruction")

        if instruction is None:
            return None

        instruction_id = cls._get_value(
            instruction, "instruction_id"
        )
        instruction_text = cls._get_value(instruction, "text", "")

        return {
            "instruction_id": instruction_id,
            "text": instruction_text,
            "stall": bool(cls._get_value(stage_slot, "stall", False)),
        }

    def record(self, state, processor):
        """
        Record one cycle.

        The saved snapshot is independent of the current pipeline state
        and processor state.
        """
        cycle_number = len(self.history) + 1

        stages = {}

        for stage_name, state_field in self.STAGE_FIELDS.items():
            stage_slot = self._get_value(state, state_field)
            stages[stage_name] = self._snapshot_stage(stage_slot)

        # Count an instruction when it reaches WB.
        wb_stage = self._get_value(state, "wb_stage")
        wb_instruction = self._get_value(wb_stage, "instruction")

        if wb_instruction is not None:
            self.completed_instructions += 1

        # M3's agreed snapshot interface.
        processor_snapshot = processor.snapshot()

        snapshot = {
            "cycle": cycle_number,
            "stages": stages,
            "forwards": deepcopy(
                self._get_value(state, "forwards", []) or []
            ),
            "registers": deepcopy(processor_snapshot["registers"]),
            "memory": deepcopy(processor_snapshot["memory"]),
            "completed_instructions": self.completed_instructions,
        }

        self.history.append(snapshot)

        return deepcopy(snapshot)

    def get_history(self):
        """Return a copy of all recorded cycle snapshots."""
        return deepcopy(self.history)

    def total_cycles(self):
        """Return the number of recorded cycles."""
        return len(self.history)