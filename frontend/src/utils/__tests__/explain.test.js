// owner: M7
// Cycle explanation helper tests

import { describe, expect, it } from 'vitest';
import { buildCycleExplanation } from '../explain';

const emptyStages = { IF: null, ID: null, EX: null, MEM: null, WB: null };

describe('buildCycleExplanation', () => {
  it('returns a fallback note for a plain cycle', () => {
    const items = buildCycleExplanation(
      {
        cycle: 1,
        stages: { ...emptyStages, IF: { instruction_id: 0, text: 'ADDI R1, R0, 1' } },
        forwards: [],
        stall: null,
        branch: null,
        flushed: [],
        registers: { R0: 0, R1: 0 },
        memory: {},
      },
      null,
    );
    expect(items).toHaveLength(1);
    expect(items[0].kind).toBe('info');
    expect(items[0].text).toContain('No hazard this cycle');
  });

  it('explains a stall, forwarding and a register write-back', () => {
    const previous = { registers: { R1: 0, R2: 0 }, memory: {} };
    const current = {
      cycle: 5,
      stages: {
        ...emptyStages,
        EX: { instruction_id: 2, text: 'LW R2, 0(R0)' },
        WB: { instruction_id: 0, text: 'ADDI R1, R0, 40' },
      },
      forwards: [
        { register: 'R2', from_stage: 'MEM', from_instruction: 1, to_instruction: 3 },
      ],
      stall: { instruction_id: 3, register: 'R2', reason: 'Load-use hazard on R2' },
      branch: null,
      flushed: [],
      registers: { R1: 40, R2: 0 },
      memory: { '0': 40 },
    };

    const items = buildCycleExplanation(current, previous);
    const kinds = items.map((item) => item.kind);
    expect(kinds).toContain('stall');
    expect(kinds).toContain('forward');
    expect(kinds).toContain('writeback');
    expect(kinds).toContain('memory');
    expect(items.find((i) => i.kind === 'stall').text).toContain('Load-use hazard on R2');
    expect(items.find((i) => i.kind === 'forward').text).toContain('R2 goes from MEM');
    expect(items.find((i) => i.kind === 'writeback').text).toContain('R1 = 40');
    expect(items.find((i) => i.kind === 'memory').text).toContain('memory[0] = 40');
  });

  it('explains a taken branch and the flushed instruction', () => {
    const items = buildCycleExplanation(
      {
        cycle: 7,
        stages: { ...emptyStages, EX: { instruction_id: 4, text: 'BNE R1, R0, 2' } },
        forwards: [],
        stall: null,
        branch: { instruction_id: 4, text: 'BNE R1, R0, 2', taken: true, target: 2 },
        flushed: [{ stage: 'ID', instruction_id: 5, text: 'ADDI R3, R2, 0' }],
        registers: {},
        memory: {},
      },
      null,
    );
    const branch = items.find((item) => item.kind === 'branch');
    expect(branch.text).toContain('is taken');
    expect(branch.text).toContain('restarts at I2');
    expect(branch.text).toContain('Flushed: I5 ADDI R3, R2, 0');
  });
});
