// owner: M7
// Page tests — full flow against the real M6 visualization components.

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Simulator } from '../pages/Simulator';
import { simulateCode } from '../services/simulationApi';

vi.mock('../services/simulationApi', () => ({
  simulateCode: vi.fn(),
  simulateFile: vi.fn(),
}));

function slot(instructionId, text, stalled = false) {
  return { instruction_id: instructionId, text, stalled };
}

const instructions = [
  {
    instruction_id: 0,
    opcode: 'ADDI',
    rd: 'R1',
    rs1: 'R0',
    rs2: null,
    immediate: 10,
    line_number: 1,
    raw: 'ADDI R1, R0, 10',
    text: 'ADDI R1, R0, 10',
  },
  {
    instruction_id: 1,
    opcode: 'ADDI',
    rd: 'R2',
    rs1: 'R0',
    rs2: null,
    immediate: 20,
    line_number: 2,
    raw: 'ADDI R2, R0, 20',
    text: 'ADDI R2, R0, 20',
  },
  {
    instruction_id: 2,
    opcode: 'ADD',
    rd: 'R3',
    rs1: 'R1',
    rs2: 'R2',
    immediate: null,
    line_number: 3,
    raw: 'ADD R3, R1, R2',
    text: 'ADD R3, R1, R2',
  },
];

const successResult = {
  success: true,
  instructions,
  history: [
    {
      cycle: 1,
      stages: {
        IF: slot(0, 'ADDI R1, R0, 10'),
        ID: null,
        EX: null,
        MEM: null,
        WB: null,
      },
      forwards: [],
      registers: { R1: 10 },
      memory: {},
      completed: 0,
      stall: null,
    },
    {
      cycle: 2,
      stages: {
        IF: slot(1, 'ADDI R2, R0, 20'),
        ID: slot(0, 'ADDI R1, R0, 10'),
        EX: null,
        MEM: null,
        WB: null,
      },
      forwards: [],
      registers: { R1: 10, R2: 20 },
      memory: {},
      completed: 0,
      stall: null,
    },
    {
      cycle: 3,
      stages: {
        IF: slot(2, 'ADD R3, R1, R2'),
        ID: slot(1, 'ADDI R2, R0, 20'),
        EX: slot(0, 'ADDI R1, R0, 10'),
        MEM: null,
        WB: null,
      },
      forwards: [],
      registers: { R1: 10, R2: 20, R3: 30 },
      memory: {},
      completed: 0,
      stall: null,
    },
  ],
  total_cycles: 3,
};

function registerCell(name) {
  return document.querySelector(`[data-register="${name}"]`);
}

describe('Simulator', () => {
  beforeEach(() => {
    vi.mocked(simulateCode).mockReset();
  });

  it('renders the pipeline diagram with instructions after clicking Run', async () => {
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    render(<Simulator />);

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));

    expect(await screen.findByText('ADDI R1, R0, 10')).toBeInTheDocument();
    expect(
      screen.getByRole('region', { name: 'Pipeline diagram' }),
    ).toBeInTheDocument();
    expect(screen.getByText('Cycle 1 / 3')).toBeInTheDocument();
    expect(registerCell('R1')).toHaveTextContent('0');
  });

  it('renders parse errors in ErrorPanel and highlights the source line', async () => {
    vi.mocked(simulateCode).mockResolvedValue({
      success: false,
      errors: [{ line: 2, message: 'Unsupported instruction: MULT', type: 'parse' }],
    });
    render(<Simulator />);

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));

    expect(
      await screen.findByText('Line 2: Unsupported instruction: MULT'),
    ).toBeInTheDocument();
    expect(screen.getByText('2')).toHaveClass('assembly-editor__line-number--error');
  });

  it('steps through cycles and updates the register viewer', async () => {
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    render(<Simulator />);

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));
    await waitFor(() => expect(registerCell('R1')).toHaveTextContent('0'));

    fireEvent.click(screen.getByRole('button', { name: 'Step' }));
    await waitFor(() => expect(registerCell('R1')).toHaveTextContent('10'));
    expect(registerCell('R1')).toHaveAttribute('data-changed', 'true');

    fireEvent.click(screen.getByRole('button', { name: 'Select cycle 3' }));
    await waitFor(() => expect(registerCell('R3')).toHaveTextContent('30'));
    expect(screen.getByText('Cycle 3 / 3')).toBeInTheDocument();
  });
});
