// owner: AI
// "AI Compiler": paste Python or C, get assembly for this ISA, see whether the
// simulator verified it, and send it to the normal simulator timeline.

import { useId, useState } from 'react';
import { compileSource } from '../services/aiCompilerApi';
import '../styles/ai-panel.css';

const LANGUAGES = [
  { value: 'python', label: 'Python' },
  { value: 'c', label: 'C' },
];

const PLACEHOLDERS = {
  python: 'def f(arr):\n    s = 0\n    for i in range(3):\n        s = s + arr[i]\n    return s',
  c: 'int f(int *arr) {\n  int s = 0;\n  for (int i = 0; i < 3; i++) {\n    s = s + arr[i];\n  }\n  return s;\n}',
};

const VERIFICATION = {
  passed: { tone: 'ok', label: 'Verified', hint: 'Matches your code on every test input.' },
  failed: { tone: 'bad', label: 'Does not match', hint: 'The generated assembly gave a different result.' },
  unverified: { tone: 'warn', label: 'Not verified', hint: 'Your code could not be run to check it.' },
};

// Messages from the API mark code with `backticks`; show those spans as <code>.
function Inline({ text }) {
  return String(text ?? '')
    .split('`')
    .map((part, index) => (index % 2 === 1 ? <code key={index}>{part}</code> : part));
}

function Change({ before, after }) {
  if (before === null || before === undefined || after === null || after === undefined) {
    return <>–</>;
  }
  if (before === after) return <>{after}</>;
  return (
    <>
      <span className="ai-panel__before">{before}</span>
      <span aria-hidden="true"> → </span>
      <span className="ai-panel__sr"> to </span>
      <strong>{after}</strong>
    </>
  );
}

export function AiCompilerPanel({ onRunAssembly }) {
  const [source, setSource] = useState('');
  const [language, setLanguage] = useState('python');
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState(null);
  const ids = { language: useId(), source: useId() };

  const canCompile = source.trim().length > 0 && !isLoading;

  const handleCompile = async () => {
    if (!canCompile) return;
    setIsLoading(true);
    setResult(null);
    try {
      setResult(await compileSource({ sourceCode: source, language }));
    } finally {
      setIsLoading(false);
    }
  };

  const verification = result?.verification ? VERIFICATION[result.verification.status] : null;
  const loadUse = (result?.hazards ?? []).filter((h) => h?.kind === 'load-use');
  const otherHazards = (result?.hazards ?? []).filter((h) => h?.kind !== 'load-use');

  return (
    <section className="ai-panel" aria-label="AI Compiler">
      <div className="ai-panel__input">
        <p className="run-panel__eyebrow">AI Compiler</p>
        <h2 className="run-panel__title">Compile code to assembly</h2>
        <p className="ai-panel__lead">
          One Python or C function. For loops need constant bounds (they are unrolled); if/else and
          while become branches. There is no multiply or divide on this ISA.
        </p>

        <div className="ai-panel__field">
          <label htmlFor={ids.language}>Language</label>
          <select
            id={ids.language}
            value={language}
            onChange={(event) => setLanguage(event.target.value)}
            disabled={isLoading}
          >
            {LANGUAGES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </div>

        <div className="ai-panel__field">
          <label htmlFor={ids.source}>Source code</label>
          <textarea
            id={ids.source}
            className="ai-panel__textarea"
            value={source}
            onChange={(event) => setSource(event.target.value)}
            placeholder={PLACEHOLDERS[language]}
            spellCheck={false}
            rows={9}
            maxLength={4000}
            disabled={isLoading}
          />
        </div>

        <button
          type="button"
          className="simulator__run"
          onClick={handleCompile}
          disabled={!canCompile}
        >
          {isLoading ? <span className="spinner" aria-hidden="true" /> : null}
          {isLoading ? 'Compiling…' : 'Compile'}
        </button>
      </div>

      <div className="ai-panel__output" aria-live="polite">
        {!result && !isLoading ? (
          <p className="ai-panel__empty">
            The assembly, the cycle count before and after reordering, and the verification result
            appear here.
          </p>
        ) : null}

        {isLoading ? (
          <p className="ai-panel__empty">
            Translating and checking the result against your code. This can take a little while.
          </p>
        ) : null}

        {result && verification ? (
          <p className={`ai-panel__verdict ai-panel__verdict--${verification.tone}`}>
            <strong>{verification.label}.</strong> {verification.hint}
            {result.verification.reason && result.verification.status !== 'passed' ? (
              <span className="ai-panel__reason">
                <Inline text={result.verification.reason} />
              </span>
            ) : null}
          </p>
        ) : null}

        {result && result.errors.length > 0 ? (
          <ul className="ai-panel__errors" role="alert">
            {result.errors.map((error, index) => (
              <li key={index}>
                <Inline text={error.message} />
              </li>
            ))}
          </ul>
        ) : null}

        {result?.success ? (
          <>
            <dl className="ai-panel__facts">
              <div>
                <dt>Cycles</dt>
                <dd>
                  <Change before={result.cycles_before} after={result.cycles_after} />
                </dd>
              </div>
              <div>
                <dt>Stalls</dt>
                <dd>
                  <Change before={result.stalls_before} after={result.stalls_after} />
                </dd>
              </div>
            </dl>

            <pre className="ai-panel__asm" aria-label="Generated assembly">
              {result.assembly}
            </pre>

            <button
              type="button"
              className="ai-panel__send"
              onClick={() => onRunAssembly?.(result.assembly)}
            >
              Run in simulator
            </button>

            {loadUse.length > 0 || otherHazards.length > 0 ? (
              <div className="ai-panel__hazards">
                <h3>Hazards</h3>
                <ul>
                  {[...loadUse, ...otherHazards].map((hazard, index) => (
                    <li key={index}>
                      <Inline text={hazard.explanation} />
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </>
        ) : null}

        {result && result.warnings.length > 0 ? (
          <ul className="ai-panel__warnings">
            {result.warnings.map((warning, index) => (
              <li key={index}>
                <Inline text={warning} />
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </section>
  );
}

export default AiCompilerPanel;
