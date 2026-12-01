// owner: M7
// TEMPORARY lightweight stand-ins for the M6 visualization components.
// The M6-owned files (CycleControls.jsx, PipelineDiagram.jsx, RegisterViewer.jsx,
// MemoryViewer.jsx) are still empty stubs in the repository. These placeholders
// use the exact agreed prop signatures so Simulator compiles and renders.
// Swap the imports in pages/Simulator.jsx to '../components/<Name>' once M6 lands.

const STAGES = ['IF', 'ID', 'EX', 'MEM', 'WB'];
const SPEEDS = [1000, 500, 250, 100];

function asText(value) {
  if (value === null || value === undefined) return '';
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  if (typeof value === 'object') return value.raw ?? value.instruction ?? value.name ?? '';
  return '';
}

function instructionText(instruction) {
  if (typeof instruction === 'string') return instruction;
  return asText(instruction);
}

export function CycleControls({
  currentCycle = 0,
  totalCycles = 0,
  isPlaying = false,
  speed = 500,
  onStep,
  onBack,
  onReset,
  onPlay,
  onPause,
  onSpeedChange,
  disabled = false,
}) {
  return (
    <section className="cycle-controls" aria-label="Cycle controls">
      <span className="cycle-controls__counter" data-testid="cycle-counter">
        Cycle {currentCycle} / {totalCycles}
      </span>
      <button type="button" onClick={onBack} disabled={disabled || currentCycle <= 0}>
        Back
      </button>
      <button type="button" onClick={onStep} disabled={disabled || currentCycle >= totalCycles}>
        Step
      </button>
      <button type="button" onClick={onReset} disabled={disabled}>
        Reset
      </button>
      {isPlaying ? (
        <button type="button" onClick={onPause} disabled={disabled}>
          Pause
        </button>
      ) : (
        <button type="button" onClick={onPlay} disabled={disabled}>
          Play
        </button>
      )}
      <label className="cycle-controls__speed">
        Speed
        <select
          aria-label="Playback speed"
          value={speed}
          disabled={disabled}
          onChange={(event) => onSpeedChange?.(Number(event.target.value))}
        >
          {SPEEDS.map((value) => (
            <option key={value} value={value}>
              {value} ms
            </option>
          ))}
        </select>
      </label>
    </section>
  );
}

export function PipelineDiagram({ instructions = [], history = [], currentCycle = 0, onSelectCycle }) {
  const list = Array.isArray(instructions) ? instructions : [];
  const historyList = Array.isArray(history) ? history : [];
  const active = historyList[Math.max(Number(currentCycle) - 1, 0)] ?? {};
  const stages = active.stages ?? {};

  return (
    <section className="pipeline-diagram" data-testid="pipeline-diagram" aria-label="Pipeline diagram">
      <div className="pipeline-diagram__heading">
        <h2>Pipeline</h2>
        <span>Cycle {currentCycle}</span>
      </div>
      <div className="pipeline-diagram__scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Instruction</th>
              {STAGES.map((stage) => (
                <th scope="col" key={stage}>
                  {stage}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {list.length === 0 ? (
              <tr>
                <td colSpan={STAGES.length + 1}>Run a simulation to see the pipeline.</td>
              </tr>
            ) : (
              list.map((instruction, index) => (
                <tr
                  key={instruction?.line ?? index}
                  onClick={() => onSelectCycle?.(index + 1)}
                  className={active?.stall ? 'pipeline-diagram__row--stall' : ''}
                >
                  <th scope="row">{instructionText(instruction)}</th>
                  {STAGES.map((stage) => (
                    <td key={stage}>{asText(stages[stage])}</td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function RegisterViewer({ registers = {}, previousRegisters = {} }) {
  const current = registers ?? {};
  const previous = previousRegisters ?? {};

  return (
    <section className="register-viewer" data-testid="register-viewer" aria-label="Registers">
      <h2>Registers</h2>
      <div className="register-viewer__grid">
        {Array.from({ length: 32 }, (_, index) => `R${index}`).map((name) => {
          const value = current[name] ?? 0;
          const changed = value !== (previous[name] ?? 0);
          return (
            <div
              key={name}
              data-testid={`register-${name}`}
              className={`register-viewer__cell${changed ? ' register-viewer__cell--changed' : ''}`}
            >
              <span className="register-viewer__name">{name}</span>
              <span className="register-viewer__value">{value}</span>
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function MemoryViewer({ memory = {}, previousMemory = {} }) {
  const current = memory ?? {};
  const previous = previousMemory ?? {};
  const entries = Object.entries(current);

  return (
    <section className="memory-viewer" data-testid="memory-viewer" aria-label="Memory">
      <h2>Memory</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Address</th>
            <th scope="col">Value</th>
          </tr>
        </thead>
        <tbody>
          {entries.length === 0 ? (
            <tr>
              <td colSpan={2}>No memory writes yet.</td>
            </tr>
          ) : (
            entries.map(([address, value]) => (
              <tr
                key={address}
                data-testid={`memory-${address}`}
                className={value !== previous[address] ? 'memory-viewer__row--changed' : ''}
              >
                <th scope="row">{address}</th>
                <td>{String(value ?? 0)}</td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </section>
  );
}
