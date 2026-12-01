// owner: M7
// Page tests — full flow

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Simulator } from '../pages/Simulator';
import { simulateCode } from '../services/simulationApi';
import { PipelineDiagram, RegisterViewer } from '../components/m6Placeholders';

vi.mock('../services/simulationApi', () => ({
  simulateCode: vi.fn(),
  simulateFile: vi.fn(),
}));

vi.mock('../components/m6Placeholders', async () => {
  const actual = await vi.importActual('../components/m6Placeholders');
  return {
    ...actual,
    PipelineDiagram: vi.fn(actual.PipelineDiagram),
    RegisterViewer: vi.fn(actual.RegisterViewer),
  };
});

const successResult = {
  success: true,
  instructions: [
    { line: 1, op: 'ADDI', raw: 'ADDI R1, R0, 10' },
    { line: 2, op: 'ADDI', raw: 'ADDI R2, R0, 20' },
    { line: 3, op: 'ADD', raw: 'ADD  R3, R1, R2' },
  ],
  history: [
    { cycle: 1, registers: { R1: 10 }, memory: {}, stages: { IF: 'ADDI R1, R0, 10' } },
    { cycle: 2, registers: { R1: 10, R2: 20 }, memory: {}, stages: { IF: 'ADDI R2, R0, 20' } },
    {
      cycle: 3,
      registers: { R1: 10, R2: 20, R3: 30 },
      memory: {},
      stages: { IF: 'ADD  R3, R1, R2' },
    },
  ],
  total_cycles: 3,
};

function lastProps(mockComponent) {
  const calls = vi.mocked(mockComponent).mock.calls;
  return calls[calls.length - 1][0];
}

describe('Simulator', () => {
  beforeEach(() => {
    vi.mocked(simulateCode).mockReset();
    vi.mocked(PipelineDiagram).mockClear();
    vi.mocked(RegisterViewer).mockClear();
  });

  it('renders the pipeline diagram with instructions after clicking Run', async () => {
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    render(<Simulator />);

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));

    await waitFor(() => {
      expect(lastProps(PipelineDiagram).instructions).toEqual(successResult.instructions);
    });
    expect(screen.getByTestId('pipeline-diagram')).toBeInTheDocument();
    expect(screen.getAllByText('ADDI R1, R0, 10').length).toBeGreaterThan(0);
    expect(screen.getByTestId('cycle-counter')).toHaveTextContent('Cycle 0 / 3');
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

  it('passes updated registers to RegisterViewer after clicking Step', async () => {
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    render(<Simulator />);

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));
    await waitFor(() => {
      expect(lastProps(RegisterViewer).registers.R1).toBe(0);
    });

    fireEvent.click(screen.getByRole('button', { name: 'Step' }));

    await waitFor(() => {
      expect(lastProps(RegisterViewer).registers.R1).toBe(10);
    });
    expect(lastProps(RegisterViewer).previousRegisters.R1).toBe(0);
    expect(screen.getByTestId('register-R1')).toHaveTextContent('10');
    expect(screen.getByTestId('cycle-counter')).toHaveTextContent('Cycle 1 / 3');
  });
});
