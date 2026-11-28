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
        """Extract instruction information from one pipeline stage."""
        if stage_slot is None:
            return None

        instruction = cls._get_value(stage_slot, "instruction")

        if instruction is None:
            return None

        return {
            "instruction_id": cls._get_value(
                instruction, "instruction_id"
            ),
            "text": cls._get_value(instruction, "text", ""),
            "stalled": bool(
                cls._get_value(
                    stage_slot,
                    "stalled",
                    cls._get_value(stage_slot, "stall", False),
                )
            ),
        }

    @classmethod
    def _snapshot_stall(cls, state):
        """Normalize the cycle's stall information."""
        stall = cls._get_value(state, "stall")

        if stall is None or stall is False:
            return None

        if isinstance(stall, str):
            return {
                "instruction_id": None,
                "register": None,
                "reason": stall,
            }

        instruction = cls._get_value(stall, "instruction")
        instruction_id = cls._get_value(stall, "instruction_id")

        if instruction_id is None and instruction is not None:
            instruction_id = cls._get_value(
                instruction, "instruction_id"
            )

        return {
            "instruction_id": instruction_id,
            "register": cls._get_value(
                stall,
                "register",
                cls._get_value(stall, "register_name"),
            ),
            "reason": cls._get_value(
                stall,
                "reason",
                cls._get_value(stall, "message", ""),
            ),
        }

    def record(self, state, processor):
        """Record one independent snapshot of a simulation cycle."""
        cycle_number = len(self.history) + 1

        stages = {
            stage_name: self._snapshot_stage(
                self._get_value(state, state_field)
            )
            for stage_name, state_field in self.STAGE_FIELDS.items()
        }

        # Count an instruction when it reaches WB.
        wb_stage = self._get_value(state, "wb_stage")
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
        }

        self.history.append(snapshot)

        return deepcopy(snapshot)

    def get_history(self):
        """Return an independent copy of all recorded snapshots."""
        return deepcopy(self.history)

    def total_cycles(self):
        """Return the number of recorded cycles."""
        return len(self.history)
