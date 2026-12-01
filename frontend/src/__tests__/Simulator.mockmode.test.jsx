// owner: M7
// Verifies the real Simulator + real API under VITE_USE_MOCK=true (no backend).

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Simulator } from '../pages/Simulator';

function registerCell(name) {
  return document.querySelector(`[data-register="${name}"]`);
}

describe('Simulator with VITE_USE_MOCK=true', () => {
  let consoleErrors;

  beforeEach(() => {
    vi.stubEnv('VITE_USE_MOCK', 'true');
    consoleErrors = [];
    vi.spyOn(console, 'error').mockImplementation((...args) => {
      consoleErrors.push(args.map(String).join(' '));
    });
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it('renders, runs the 7-cycle basic mock, and steps registers without runtime errors', async () => {
    render(<Simulator />);

    expect(screen.getByRole('heading', { name: 'MicroArch Lab' })).toBeInTheDocument();
    expect(
      screen.getByRole('region', { name: 'Pipeline diagram' }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));
    await waitFor(() => {
      expect(screen.getByText('Cycle 1 / 7')).toBeInTheDocument();
    });

    // The real engine writes R1 during WB, which the basic mock reaches in C5,
    // so four steps move from cycle 1 to cycle 5.
    for (let i = 0; i < 4; i += 1) {
      fireEvent.click(screen.getByRole('button', { name: 'Step' }));
    }
    expect(screen.getByText('Cycle 5 / 7')).toBeInTheDocument();
    expect(registerCell('R1')).toHaveTextContent('10');
    expect(consoleErrors).toEqual([]);
  });

  it('runs the 9-cycle load-use mock loaded from the example dropdown', async () => {
    render(<Simulator />);

    fireEvent.change(screen.getByLabelText('Load example'), {
      target: { value: 'load_use.asm' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Run' }));

    await waitFor(() => {
      expect(screen.getByText('Cycle 1 / 9')).toBeInTheDocument();
    });
    expect(consoleErrors).toEqual([]);
  });

  it('renders the mock parse error through ErrorPanel without crashing', async () => {
    render(<Simulator />);

    fireEvent.change(screen.getByLabelText('Load example'), {
      target: { value: 'error_unsupported_opcode.asm' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Run' }));

    expect(
      await screen.findByText('Line 2: Unsupported instruction: MULT'),
    ).toBeInTheDocument();
    expect(screen.getByText('2')).toHaveClass('assembly-editor__line-number--error');
    expect(consoleErrors).toEqual([]);
  });
});
