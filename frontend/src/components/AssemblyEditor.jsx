// owner: M7
// Monospace assembly editor with synchronized line numbers and error markers.

import { useMemo, useRef } from 'react';
import { EXAMPLES } from '../constants/examples';

export function AssemblyEditor({ code = '', onChange, errors = [] }) {
  const gutterRef = useRef(null);
  const textareaRef = useRef(null);

  const lines = useMemo(() => String(code).split('\n'), [code]);
  const errorLines = useMemo(
    () =>
      new Set(
        (Array.isArray(errors) ? errors : [])
          .map((error) => Number(error?.line))
          .filter((line) => Number.isInteger(line)),
      ),
    [errors],
  );

  const handleExampleChange = (event) => {
    const name = event.target.value;
    const example = EXAMPLES.find((item) => item.name === name);
    if (example) onChange?.(example.code);
    event.target.value = '';
  };

  const syncScroll = () => {
    if (gutterRef.current && textareaRef.current) {
      gutterRef.current.scrollTop = textareaRef.current.scrollTop;
    }
  };

  return (
    <section className="assembly-editor" aria-label="Assembly editor">
      <div className="assembly-editor__header">
        <label htmlFor="assembly-code">Assembly source</label>
        <label className="assembly-editor__example">
          <span>Load example</span>
          <select
            aria-label="Load example"
            defaultValue=""
            onChange={handleExampleChange}
          >
            <option value="" disabled>
              Choose an example…
            </option>
            {EXAMPLES.map((example) => (
              <option key={example.name} value={example.name}>
                {example.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="assembly-editor__body">
        <div className="assembly-editor__gutter" ref={gutterRef} aria-hidden="true">
          {lines.map((_, index) => {
            const lineNumber = index + 1;
            const hasError = errorLines.has(lineNumber);
            return (
              <span
                key={lineNumber}
                data-line={lineNumber}
                className={`assembly-editor__line-number${hasError ? ' assembly-editor__line-number--error' : ''}`}
                title={hasError ? 'Line contains an error' : undefined}
              >
                {lineNumber}
              </span>
            );
          })}
        </div>
        <textarea
          id="assembly-code"
          ref={textareaRef}
          className="assembly-editor__textarea"
          aria-label="Assembly code"
          spellCheck={false}
          value={code}
          onChange={(event) => onChange?.(event.target.value)}
          onScroll={syncScroll}
          aria-invalid={errorLines.size > 0}
        />
      </div>
    </section>
  );
}

export default AssemblyEditor;
