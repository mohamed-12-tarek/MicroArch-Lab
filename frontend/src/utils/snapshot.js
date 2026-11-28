// owner: M7
// Pure helpers for reading backend history. No processor behaviour lives here:
// a "step" is only an index change into the history array returned by the API.

export const REGISTER_NAMES = Array.from({ length: 32 }, (_, index) => `R${index}`);

export function zeroRegisters() {
  return REGISTER_NAMES.reduce((registers, name) => {
    registers[name] = 0;
    return registers;
  }, {});
}

export function snapshotAt(history, cycle) {
  const list = Array.isArray(history) ? history : [];
  const index = Number(cycle) - 1;

  if (!Number.isInteger(index) || index < 0 || index >= list.length) {
    return { registers: zeroRegisters(), memory: {}, stages: {} };
  }

  const snapshot = list[index] ?? {};

  return {
    registers: { ...zeroRegisters(), ...(snapshot.registers ?? {}) },
    memory: { ...(snapshot.memory ?? {}) },
    stages: { ...(snapshot.stages ?? {}) },
  };
}
