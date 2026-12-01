// owner: M7
// Page tests — full flow against the real M6 visualization components.

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Simulator } from '../pages/Simulator';
import { simulateCode } from '../services/simulationApi';
import basicMock from '../mocks/simulate-success.json';

vi.mock('../services/simulationApi', () => ({
  simulateCode: vi.fn(),
  simulateFile: vi.fn(),
}));

function registerCell(name) {
  return document.querySelector(`[data-register="${name}"]`);
}

describe('Simulator', () => {
  beforeEach(() => {
    vi.mocked(simulateCode).mockReset();
  });

  it('renders the pipeline diagram with instructions after clicking Run', async () => {
    vi.mocked(simulateCode).mockResolvedValue(basicMock);
    render(<Simulator />);

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));

    expect(await screen.findByText('ADDI R1, R0, 10')).toBeInTheDocument();
    expect(
      screen.getByRole('region', { name: 'Pipeline diagram' }),
    ).toBeInTheDocument();
    // A run starts on cycle 1, which is also the snapshot on screen.
    expect(screen.getByText('Cycle 1 / 7')).toBeInTheDocument();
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
    vi.mocked(simulateCode).mockResolvedValue(basicMock);
    render(<Simulator />);

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));
    await waitFor(() => expect(registerCell('R1')).toHaveTextContent('0'));

    // basic.asm writes R1 back in cycle 5.
    for (let i = 0; i < 4; i += 1) {
      fireEvent.click(screen.getByRole('button', { name: 'Step' }));
    }
    await waitFor(() => expect(registerCell('R1')).toHaveTextContent('10'));
    expect(registerCell('R1')).toHaveAttribute('data-changed', 'true');
    expect(screen.getByText('Cycle 5 / 7')).toBeInTheDocument();

    // Jumping to a cycle through the timeline shows that cycle's snapshot.
    fireEvent.click(screen.getByRole('button', { name: 'Select cycle 6' }));
    await waitFor(() => expect(registerCell('R2')).toHaveTextContent('20'));
    expect(screen.getByText('Cycle 6 / 7')).toBeInTheDocument();
  });
});
