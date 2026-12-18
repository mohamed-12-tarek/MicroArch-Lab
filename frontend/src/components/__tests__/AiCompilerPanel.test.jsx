// owner: AI
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AiCompilerPanel from '../AiCompilerPanel';
import { compileSource } from '../../services/aiCompilerApi';

vi.mock('../../services/aiCompilerApi', () => ({ compileSource: vi.fn() }));

const ASM = 'ADDI R5, R0, 0\nLW R2, 0(R0)\nLW R3, 4(R0)\nADD R5, R5, R2';

const SUCCESS = {
  success: true,
  assembly: ASM,
  cycles_before: 14,
  cycles_after: 11,
  stalls_before: 3,
  stalls_after: 0,
  optimized: true,
  hazards: [
    { kind: 'load-use', register: 'R2', resolved: true, explanation: 'ADD read R2 right after LW; reordered.' },
    { kind: 'forwarding', register: null, resolved: true, explanation: '2 reads were forwarded.' },
  ],
  verification: { status: 'passed', reason: null, cases_checked: 7 },
  errors: [],
  warnings: ['Reordering attempt 1 rejected: nope'],
};

function type(text) {
  fireEvent.change(screen.getByLabelText('Source code'), { target: { value: text } });
}

describe('AiCompilerPanel', () => {
  beforeEach(() => {
    vi.mocked(compileSource).mockReset();
  });

  it('disables Compile until there is source code', () => {
    render(<AiCompilerPanel />);
    expect(screen.getByRole('button', { name: 'Compile' })).toBeDisabled();
    type('def f(a): return a');
    expect(screen.getByRole('button', { name: 'Compile' })).toBeEnabled();
  });

  it('sends the code and the chosen language', async () => {
    vi.mocked(compileSource).mockResolvedValue(SUCCESS);
    render(<AiCompilerPanel />);

    fireEvent.change(screen.getByLabelText('Language'), { target: { value: 'c' } });
    type('int f(int a) { return a; }');
    fireEvent.click(screen.getByRole('button', { name: 'Compile' }));

    await screen.findByLabelText('Generated assembly');
    expect(compileSource).toHaveBeenCalledWith({
      sourceCode: 'int f(int a) { return a; }',
      language: 'c',
    });
  });

  it('shows assembly, before/after cycles and stalls, verification and hazards', async () => {
    vi.mocked(compileSource).mockResolvedValue(SUCCESS);
    render(<AiCompilerPanel />);
    type('def f(arr): ...');
    fireEvent.click(screen.getByRole('button', { name: 'Compile' }));

    const asm = await screen.findByLabelText('Generated assembly');
    expect(asm).toHaveTextContent('LW R2, 0(R0)');
    expect(screen.getByText('Verified.')).toBeInTheDocument();

    const cycles = screen.getByText('Cycles').closest('div');
    expect(cycles).toHaveTextContent('14');
    expect(cycles).toHaveTextContent('11');
    const stalls = screen.getByText('Stalls').closest('div');
    expect(stalls).toHaveTextContent('3');
    expect(stalls).toHaveTextContent('0');

    expect(screen.getByText('ADD read R2 right after LW; reordered.')).toBeInTheDocument();
    expect(screen.getByText('Reordering attempt 1 rejected: nope')).toBeInTheDocument();
  });

  it('sends the assembly to the simulator', async () => {
    vi.mocked(compileSource).mockResolvedValue(SUCCESS);
    const onRunAssembly = vi.fn();
    render(<AiCompilerPanel onRunAssembly={onRunAssembly} />);
    type('x');
    fireEvent.click(screen.getByRole('button', { name: 'Compile' }));

    fireEvent.click(await screen.findByRole('button', { name: 'Run in simulator' }));
    expect(onRunAssembly).toHaveBeenCalledWith(ASM);
  });

  it('shows a failed verification with its reason and offers no assembly', async () => {
    vi.mocked(compileSource).mockResolvedValue({
      success: false,
      assembly: null,
      hazards: [],
      warnings: [],
      verification: { status: 'failed', reason: 'Case 2: expected 4 but R5 holds 2', cases_checked: 1 },
      errors: [{ line: null, message: 'The generated assembly does not match your code.', type: 'verification' }],
    });
    render(<AiCompilerPanel />);
    type('x');
    fireEvent.click(screen.getByRole('button', { name: 'Compile' }));

    expect(await screen.findByText('Does not match.')).toBeInTheDocument();
    expect(screen.getByText(/Case 2: expected 4 but R5 holds 2/)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('does not match your code');
    expect(screen.queryByLabelText('Generated assembly')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Run in simulator' })).not.toBeInTheDocument();
  });

  it('shows the unsupported-construct message from the pre-check', async () => {
    vi.mocked(compileSource).mockResolvedValue({
      success: false, assembly: null, hazards: [], warnings: [], verification: null,
      errors: [{ line: null, message: 'Multiplication (*) is not supported. Supported: ...', type: 'unsupported' }],
    });
    render(<AiCompilerPanel />);
    type('def f(a, b): return a * b');
    fireEvent.click(screen.getByRole('button', { name: 'Compile' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Multiplication (*) is not supported');
  });

  it('labels an unverified result clearly but still allows running it', async () => {
    vi.mocked(compileSource).mockResolvedValue({
      ...SUCCESS,
      verification: { status: 'unverified', reason: 'No C compiler is installed.', cases_checked: 0 },
    });
    render(<AiCompilerPanel />);
    type('x');
    fireEvent.click(screen.getByRole('button', { name: 'Compile' }));

    expect(await screen.findByText('Not verified.')).toBeInTheDocument();
    expect(screen.getByText(/No C compiler is installed/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Run in simulator' })).toBeInTheDocument();
  });

  it('renders `backticked` spans of API messages as code', async () => {
    vi.mocked(compileSource).mockResolvedValue({
      ...SUCCESS,
      hazards: [{ kind: 'load-use', explanation: '`ADD R5, R5, R2` read R2 after `LW R2, 0(R0)`.' }],
    });
    render(<AiCompilerPanel />);
    type('x');
    fireEvent.click(screen.getByRole('button', { name: 'Compile' }));

    const code = await screen.findByText('ADD R5, R5, R2');
    expect(code.tagName).toBe('CODE');
    expect(screen.queryByText(/`/)).not.toBeInTheDocument();
  });

  it('disables the controls while compiling', async () => {
    let finish;
    vi.mocked(compileSource).mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    render(<AiCompilerPanel />);
    type('x');
    fireEvent.click(screen.getByRole('button', { name: 'Compile' }));

    expect(await screen.findByRole('button', { name: 'Compiling…' })).toBeDisabled();
    expect(screen.getByLabelText('Source code')).toBeDisabled();

    finish(SUCCESS);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Compile' })).toBeEnabled());
  });
});
