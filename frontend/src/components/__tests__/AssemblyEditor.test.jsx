// owner: M7
// Editor tests

import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { AssemblyEditor } from '../AssemblyEditor';

describe('AssemblyEditor', () => {
  it('renders one synchronized line number per code line', () => {
    render(<AssemblyEditor code={'ADDI R1, R0, 1\nADD R2, R1, R1\nNOP'} onChange={vi.fn()} />);

    expect(screen.getByText('1')).toBeInTheDocument();
    expect(screen.getByText('2')).toBeInTheDocument();
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByLabelText('Assembly code')).toHaveValue(
      'ADDI R1, R0, 1\nADD R2, R1, R1\nNOP',
    );
  });

  it('highlights lines listed in the errors array', () => {
    const { container } = render(
      <AssemblyEditor
        code={'ADDI R1, R0, 1\nMULT R2, R1, R1\nADD R3, R1, R2'}
        onChange={vi.fn()}
        errors={[{ line: 2, message: 'Unsupported instruction: MULT' }]}
      />,
    );

    expect(screen.getByText('2')).toHaveClass('assembly-editor__line-number--error');
    expect(screen.getByText('1')).not.toHaveClass('assembly-editor__line-number--error');
    expect(container.querySelector('[data-line="2"]')).toBeInTheDocument();
    expect(screen.getByLabelText('Assembly code')).toHaveAttribute('aria-invalid', 'true');
  });

  it('calls onChange as the user types', () => {
    const onChange = vi.fn();
    render(<AssemblyEditor code="NOP" onChange={onChange} />);

    fireEvent.change(screen.getByLabelText('Assembly code'), {
      target: { value: 'ADD R1, R2, R3' },
    });

    expect(onChange).toHaveBeenCalledWith('ADD R1, R2, R3');
  });

  it('loads a built-in example from the dropdown', () => {
    const onChange = vi.fn();
    render(<AssemblyEditor code="" onChange={onChange} />);

    fireEvent.change(screen.getByLabelText('Load example'), {
      target: { value: 'load_use.asm' },
    });

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toContain('LW   R2, 0(R0)');
    expect(onChange.mock.calls[0][0]).toContain('SW   R1, 0(R0)');
  });
});
