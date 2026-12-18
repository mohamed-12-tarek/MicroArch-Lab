// owner: M7
// Pure helper: turn one recorded cycle snapshot into short explanation items.
// It only reads fields the backend already returns (stages, forwards, stall,
// branch, flushed, registers, memory); no processor logic lives here.

function changedRegisters(previousRegisters = {}, currentRegisters = {}) {
  const changed = [];
  for (const name of Object.keys(currentRegisters)) {
    if (name === 'R0') continue;
    const before = previousRegisters[name] ?? 0;
    if (before !== currentRegisters[name]) changed.push(name);
  }
  return changed;
}

function changedMemory(previousMemory = {}, currentMemory = {}) {
  const changed = [];
  for (const address of Object.keys(currentMemory)) {
    if (previousMemory[address] !== currentMemory[address]) {
      changed.push({ address, value: currentMemory[address] });
    }
  }
  return changed;
}

export function buildCycleExplanation(snapshot, previousSnapshot) {
  if (!snapshot || typeof snapshot !== 'object') return [];

  const items = [];
  const stages = snapshot.stages || {};

  if (snapshot.stall) {
    const reason = snapshot.stall.reason || 'The pipeline stopped for one cycle';
    items.push({
      kind: 'stall',
      text: `Stall: ${reason}. IF and ID hold their instructions and a bubble enters EX.`,
    });
  }

  for (const forward of snapshot.forwards || []) {
    items.push({
      kind: 'forward',
      text: `Forwarding: ${forward.register} goes from ${forward.from_stage} (I${forward.from_instruction}) to EX (I${forward.to_instruction}). The value is used now, without a stall.`,
    });
  }

  if (snapshot.branch) {
    const { instruction_id: id, text, taken, target } = snapshot.branch;
    let line = taken
      ? `Branch: I${id} (${text}) is taken, so fetch restarts at I${target}.`
      : `Branch: I${id} (${text}) is not taken, so fetch continues with the next instruction.`;
    const flushed = Array.isArray(snapshot.flushed) ? snapshot.flushed : [];
    if (flushed.length > 0) {
      const names = flushed
        .map((item) => `I${item.instruction_id} ${item.text} (was in ${item.stage})`)
        .join(', ');
      line += ` Flushed: ${names}.`;
    }
    items.push({ kind: 'branch', text: line });
  }

  if (previousSnapshot && typeof previousSnapshot === 'object') {
    const registers = changedRegisters(previousSnapshot.registers, snapshot.registers);
    if (registers.length > 0) {
      const wb = stages.WB;
      const values = registers
        .map((name) => `${name} = ${snapshot.registers[name]}`)
        .join(', ');
      items.push({
        kind: 'writeback',
        text: wb
          ? `Write-back: I${wb.instruction_id} (${wb.text}) wrote ${values}.`
          : `Registers changed: ${values}.`,
      });
    }

    const memory = changedMemory(previousSnapshot.memory, snapshot.memory);
    if (memory.length > 0) {
      const values = memory
        .map((entry) => `memory[${entry.address}] = ${entry.value}`)
        .join(', ');
      items.push({ kind: 'memory', text: `Memory written: ${values}.` });
    }
  }

  if (items.length === 0) {
    const ex = stages.EX;
    items.push({
      kind: 'info',
      text: ex
        ? `No hazard this cycle: I${ex.instruction_id} (${ex.text}) is in EX and the pipeline moves forward.`
        : 'No hazard this cycle: every instruction moves one stage forward.',
    });
  }

  return items;
}

export default buildCycleExplanation;
