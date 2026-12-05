// owner: M7
// Built-in assembly programs used by the editor dropdown and as default code.
// Mirrors the eleven programs in `examples/` so the UI and the docs agree.

export const EXAMPLES = [
  {
    name: 'basic.asm',
    code: ['ADDI R1, R0, 10', 'ADDI R2, R0, 20', 'ADD  R3, R1, R2'].join('\n'),
  },
  {
    name: 'independent.asm',
    code: [
      'ADDI R1, R0, 1',
      'ADDI R2, R0, 2',
      'ADDI R3, R0, 3',
      'ADDI R4, R0, 4',
      'ADDI R5, R0, 5',
      'ADD  R6, R1, R2',
    ].join('\n'),
  },
  {
    name: 'arithmetic.asm',
    code: [
      'ADDI R1, R0, 12',
      'ADDI R2, R0, 10',
      'ADD  R3, R1, R2',
      'SUB  R4, R1, R2',
      'AND  R5, R1, R2',
      'OR   R6, R1, R2',
    ].join('\n'),
  },
  {
    name: 'branches.asm',
    code: [
      'ADDI R1, R0, 5       # counter',
      'ADDI R2, R0, 0       # sum',
      'loop:',
      'ADD  R2, R2, R1',
      'ADDI R1, R1, -1      # decrement the counter',
      'BNE  R1, R0, loop    # repeat while the counter is not zero',
      'ADDI R3, R2, 0       # R3 = 15',
    ].join('\n'),
  },
  {
    name: 'directives.asm',
    code: [
      '.data',
      'first:  .word 10',
      'second: .word 20',
      '',
      '.text',
      'LW  R1, first(R0)     # 10',
      'LW  R2, second(R0)    # 20',
      'NOP',
      'ADD R3, R1, R2        # 30',
    ].join('\n'),
  },
  {
    name: 'forwarding.asm',
    code: [
      'ADDI  R1,  R0,  7',
      'ADDI  R2,  R0,  3',
      'ADD   R3,  R1,  R2',
      'SUB   R4,  R1,  R2',
      'AND   R5,  R3,  R4',
      'OR    R6,  R3,  R4',
      'NOP',
      'ADD   R31, R6,  R0',
    ].join('\n'),
  },
  {
    name: 'load_use.asm',
    code: ['ADDI R1, R0, 20', 'SW   R1, 0(R0)', 'LW   R2, 0(R0)', 'ADD  R3, R2, R2'].join(
      '\n',
    ),
  },
  {
    name: 'memory.asm',
    code: ['ADDI R1, R0, 100', 'ADDI R2, R0, 8', 'SW   R1, 0(R2)', 'LW   R3, 0(R2)'].join('\n'),
  },
  {
    name: 'nop_and_r0.asm',
    code: ['ADDI R0, R0, 5', 'ADD  R1, R0, R0', 'NOP', 'ADDI R2, R0, 7'].join('\n'),
  },
  {
    name: 'error_unsupported_opcode.asm',
    code: ['ADDI R1, R0, 5', 'MULT R2, R1, R1'].join('\n'),
  },
  {
    name: 'error_memory_alignment.asm',
    code: ['ADDI R1, R0, 2', 'LW   R2, 0(R1)'].join('\n'),
  },
];

export const DEFAULT_CODE = EXAMPLES[0].code;

export function getExample(name) {
  return EXAMPLES.find((example) => example.name === name) ?? null;
}
