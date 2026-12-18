// owner: M7
// Main page: input, errors, and the simulation views in the agreed order.

import { Fragment, useCallback, useEffect, useMemo } from 'react';
import { AssemblyEditor } from '../components/AssemblyEditor';
import { FileUpload } from '../components/FileUpload';
import { ErrorPanel } from '../components/ErrorPanel';
import AiCompilerPanel from '../components/AiCompilerPanel';
import CycleControls from '../components/CycleControls';
import PipelineDiagram from '../components/PipelineDiagram';
import CycleExplanation from '../components/CycleExplanation';
import RegisterViewer from '../components/RegisterViewer';
import MemoryViewer from '../components/MemoryViewer';
import { useSimulation } from '../hooks/useSimulation';
import { snapshotAt } from '../utils/snapshot';

const STAGES = ['IF', 'ID', 'EX', 'MEM', 'WB'];

function PipelineMark() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <rect x="2" y="4" width="7" height="7" rx="1.5" fill="currentColor" opacity="0.95" />
      <rect x="10" y="9" width="7" height="7" rx="1.5" fill="currentColor" opacity="0.7" />
      <rect x="18" y="14" width="4" height="4" rx="1" fill="currentColor" opacity="0.45" />
    </svg>
  );
}

function RunIcon() {
  return (
    <svg viewBox="0 0 16 16" fill="none" aria-hidden="true" focusable="false">
      <path d="M4.5 3.2v9.6c0 .5.55.8.97.53l7.4-4.8a.63.63 0 0 0 0-1.06l-7.4-4.8a.63.63 0 0 0-.97.53Z" fill="currentColor" />
    </svg>
  );
}

export function Simulator() {
  const {
    code,
    setCode,
    result,
    errors,
    currentCycle,
    isPlaying,
    isLoading,
    totalCycles,
    forwarding,
    setForwarding,
    loadUseStall,
    setLoadUseStall,
    runCode,
    runFile,
    step,
    back,
    reset,
    play,
    pause,
    selectCycle,
  } = useSimulation();

  const instructions = Array.isArray(result?.instructions) ? result.instructions : [];
  const history = Array.isArray(result?.history) ? result.history : [];
  const current = snapshotAt(history, currentCycle);
  const previous = snapshotAt(history, currentCycle - 1);
  const rawCurrent = currentCycle > 0 ? history[currentCycle - 1] ?? null : null;
  const rawPrevious = currentCycle > 1 ? history[currentCycle - 2] ?? null : null;

  const stallCount = useMemo(() => {
    if (typeof result?.stall_count === 'number') return result.stall_count;
    return history.reduce((total, cycle) => total + (cycle?.stall ? 1 : 0), 0);
  }, [result, history]);

  const forwardCount = useMemo(
    () =>
      history.reduce(
        (total, cycle) => total + (Array.isArray(cycle?.forwards) ? cycle.forwards.length : 0),
        0,
      ),
    [history],
  );

  const handleRun = useCallback(() => {
    if (!isLoading) runCode(code);
  }, [code, isLoading, runCode]);

  // Ctrl/Cmd + Enter runs the program from anywhere on the page.
  useEffect(() => {
    const onKeyDown = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
        event.preventDefault();
        handleRun();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [handleRun]);

  const engine = result?.engine ?? (result ? 'simplified' : 'idle');
  const engineLabel = engine === 'real' ? 'Real engine' : engine === 'idle' ? 'Awaiting run' : engine;

  return (
    <>
      <header className="app-header">
        <div className="app-header__inner">
          <div className="app-brand">
            <span className="app-brand__mark">
              <PipelineMark />
            </span>
            <div>
              <p className="app-brand__eyebrow">Microarchitecture sandbox</p>
              <h1>MicroArch Lab</h1>
              <p className="app-brand__tagline">
                A cycle-accurate five-stage RISC pipeline — step it, stall it, forward it.
              </p>
            </div>
          </div>

          <div className="app-header__meta">
            <span className="stage-flow" aria-label="Pipeline stages IF, ID, EX, MEM, WB">
              {STAGES.map((stage, index) => (
                <Fragment key={stage}>
                  <span className="stage-flow__chip">{stage}</span>
                  {index < STAGES.length - 1 ? (
                    <span className="stage-flow__arrow" aria-hidden="true">→</span>
                  ) : null}
                </Fragment>
              ))}
            </span>
          </div>
        </div>
      </header>

      <main className="simulator">
        <div className="simulator__board">
          <section className="simulator__editor" aria-label="Simulation input">
            <AssemblyEditor code={code} onChange={setCode} errors={errors} />
          </section>

          <aside className="run-panel" aria-label="Run panel">
            <p className="run-panel__eyebrow">Simulation</p>
            <h2 className="run-panel__title">Run the program</h2>

            <button
              type="button"
              className="simulator__run"
              onClick={handleRun}
              disabled={isLoading}
              aria-keyshortcuts="Control+Enter"
            >
              {isLoading ? <span className="spinner" aria-hidden="true" /> : <RunIcon />}
              {isLoading ? 'Running…' : 'Run'}
            </button>

            <p className="run-panel__hint">
              <span className="kbd">Ctrl</span> + <span className="kbd">↵</span> runs it too
            </p>

            <FileUpload onFile={runFile} disabled={isLoading} />

            <div className="run-panel__divider" />

            <div className="run-panel__switches" role="group" aria-label="Pipeline options">
              <label className="run-panel__switch">
                <input
                  type="checkbox"
                  checked={forwarding}
                  onChange={(event) => setForwarding(event.target.checked)}
                  disabled={isLoading}
                />
                <span>Forwarding</span>
              </label>
              <label className="run-panel__switch">
                <input
                  type="checkbox"
                  checked={loadUseStall}
                  onChange={(event) => setLoadUseStall(event.target.checked)}
                  disabled={isLoading}
                />
                <span>Load-use stall</span>
              </label>
            </div>
            <p className="run-panel__switch-note">
              Forwarding off: instructions wait until WB (more stalls). Load-use stall off: load-use
              hazards are not stopped, so results can be wrong.
            </p>

            <div className="run-panel__divider" />

            <dl className="run-panel__facts">
              <div>
                <dt>Engine</dt>
                <dd>
                  <span className="run-panel__status">
                    <span className={`run-panel__dot run-panel__dot--${engine === 'real' ? 'real' : engine === 'unavailable' ? 'unavailable' : 'idle'}`} aria-hidden="true" />
                    {engineLabel}
                  </span>
                </dd>
              </div>
              <div>
                <dt>Instructions</dt>
                <dd>{instructions.length}</dd>
              </div>
              <div>
                <dt>Cycles</dt>
                <dd>{totalCycles}</dd>
              </div>
              <div>
                <dt>Stalls</dt>
                <dd>{stallCount}</dd>
              </div>
              <div>
                <dt>Forwards</dt>
                <dd>{forwardCount}</dd>
              </div>
            </dl>

            <p className="run-panel__note">
              Every instruction moves at most one stage per cycle; load-use hazards cost exactly one
              cycle.
            </p>
          </aside>
        </div>

        <AiCompilerPanel onRunAssembly={runCode} />

        <ErrorPanel errors={errors} />

        <div className="simulator__timeline">
          <CycleControls
            currentCycle={currentCycle}
            totalCycles={totalCycles}
            isPlaying={isPlaying}
            onStep={step}
            onBack={back}
            onReset={reset}
            onPlay={play}
            onPause={pause}
            onSeek={selectCycle}
            disabled={!result || isLoading}
          />

          <PipelineDiagram
            instructions={instructions}
            history={history}
            currentCycle={currentCycle}
            onSelectCycle={selectCycle}
          />

          <CycleExplanation
            snapshot={rawCurrent}
            previousSnapshot={rawPrevious}
            currentCycle={currentCycle}
          />
        </div>

        <div className="simulator__bottom">
          <RegisterViewer
            registers={current.registers}
            previousRegisters={previous.registers}
          />
          <MemoryViewer memory={current.memory} previousMemory={previous.memory} />
        </div>

        <footer className="app-footer">
          <span>Cycle-accurate model</span>
          <code>total_cycles = executed + 4 + stalls + 2 × taken</code>
        </footer>
      </main>
    </>
  );
}

export default Simulator;
