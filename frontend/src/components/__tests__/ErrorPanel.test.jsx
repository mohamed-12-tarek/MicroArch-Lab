// owner: M7
// ErrorPanel tests

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ErrorPanel } from '../ErrorPanel';

describe('ErrorPanel', () => {
  it('renders errors that have a line number as "Line X: message"', () => {
    render(
      <ErrorPanel errors={[{ line: 2, message: 'Unsupported instruction: MULT', type: 'parse' }]} />,
    );

    expect(screen.getByText('Line 2: Unsupported instruction: MULT')).toBeInTheDocument();
  });

  it('renders messages without a line number when line is null or missing', () => {
    render(
      <ErrorPanel
        errors={[
          { line: null, message: 'Server connection failed or invalid request', type: 'request' },
          { message: 'Another problem' },
        ]}
      />,
    );

    expect(
      screen.getByText('Server connection failed or invalid request'),
    ).toBeInTheDocument();
    expect(screen.getByText('Another problem')).toBeInTheDocument();
    expect(screen.queryByText(/^Line /)).not.toBeInTheDocument();
  });

  it('renders nothing when errors are empty', () => {
    const { container } = render(<ErrorPanel errors={[]} />);

    expect(container.firstChild).toBeNull();
  });
});
