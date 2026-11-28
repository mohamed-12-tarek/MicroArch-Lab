// owner: M7
// Verifies the real Simulator + real API under VITE_USE_MOCK=true (no backend).

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Simulator } from '../pages/Simulator';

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
    expect(screen.getByTestId('pipeline-diagram')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Run' }));
    await waitFor(() => {
      expect(screen.getByTestId('cycle-counter')).toHaveTextContent('Cycle 0 / 7');
    });

    fireEvent.click(screen.getByRole('button', { name: 'Step' }));
    expect(screen.getByTestId('register-R1')).toHaveTextContent('10');
    expect(consoleErrors).toEqual([]);
  });

  it('runs the 9-cycle load-use mock loaded from the example dropdown', async () => {
    render(<Simulator />);

    fireEvent.change(screen.getByLabelText('Load example'), {
      target: { value: 'load_use.asm' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Run' }));

    await waitFor(() => {
      expect(screen.getByTestId('cycle-counter')).toHaveTextContent('Cycle 0 / 9');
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
