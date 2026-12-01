// owner: M7
// Upload tests

import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { FileUpload } from '../FileUpload';

function selectFile(input, file) {
  fireEvent.change(input, { target: { files: [file] } });
}

describe('FileUpload', () => {
  it('accepts a valid .asm file and passes it to the handler', () => {
    const onFile = vi.fn();
    render(<FileUpload onFile={onFile} />);
    const file = new File(['ADDI R1, R0, 1'], 'program.asm');

    selectFile(screen.getByLabelText('Upload assembly file'), file);

    expect(onFile).toHaveBeenCalledWith(file);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('accepts uppercase .ASM extensions', () => {
    const onFile = vi.fn();
    render(<FileUpload onFile={onFile} />);

    selectFile(screen.getByLabelText('Upload assembly file'), new File(['NOP'], 'PROG.ASM'));

    expect(onFile).toHaveBeenCalledTimes(1);
  });

  it('rejects .txt files with a clear error', () => {
    const onFile = vi.fn();
    render(<FileUpload onFile={onFile} />);

    selectFile(screen.getByLabelText('Upload assembly file'), new File(['NOP'], 'notes.txt'));

    expect(onFile).not.toHaveBeenCalled();
    expect(screen.getByRole('alert')).toHaveTextContent(/only \.asm files/i);
  });

  it('rejects files larger than 100KB', () => {
    const onFile = vi.fn();
    render(<FileUpload onFile={onFile} />);
    const bigFile = new File(['x'.repeat(100 * 1024 + 1)], 'big.asm');

    selectFile(screen.getByLabelText('Upload assembly file'), bigFile);

    expect(onFile).not.toHaveBeenCalled();
    expect(screen.getByRole('alert')).toHaveTextContent(/maximum size is 100KB/i);
  });

  it('clears the validation error when a valid file is selected afterwards', () => {
    const onFile = vi.fn();
    render(<FileUpload onFile={onFile} />);
    const input = screen.getByLabelText('Upload assembly file');

    selectFile(input, new File(['NOP'], 'bad.txt'));
    expect(screen.getByRole('alert')).toBeInTheDocument();

    selectFile(input, new File(['NOP'], 'good.asm'));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(onFile).toHaveBeenCalledTimes(1);
  });
});
