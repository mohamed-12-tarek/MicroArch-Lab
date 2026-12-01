// owner: M7
// Main page: input, errors, and the simulation views in the agreed order.

import { AssemblyEditor } from '../components/AssemblyEditor';
import { FileUpload } from '../components/FileUpload';
import { ErrorPanel } from '../components/ErrorPanel';
import CycleControls from '../components/CycleControls';
import PipelineDiagram from '../components/PipelineDiagram';
import RegisterViewer from '../components/RegisterViewer';
import MemoryViewer from '../components/MemoryViewer';
import { useSimulation } from '../hooks/useSimulation';
import { snapshotAt } from '../utils/snapshot';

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

  const handleRun = () => {
    runCode(code);
  };

  return (
    <main className="simulator">
      <header className="simulator__header">
        <h1>MicroArch Lab</h1>
        <p>5-stage MIPS-like pipeline simulator (IF → ID → EX → MEM → WB)</p>
      </header>

      <section className="simulator__input" aria-label="Simulation input">
        <AssemblyEditor code={code} onChange={setCode} errors={errors} />
        <div className="simulator__input-actions">
          <FileUpload onFile={runFile} disabled={isLoading} />
          <button type="button" className="simulator__run" onClick={handleRun} disabled={isLoading}>
            {isLoading ? 'Running…' : 'Run'}
          </button>
        </div>
      </section>

      <ErrorPanel errors={errors} />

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

      <div className="simulator__bottom">
        <RegisterViewer
          registers={current.registers}
          previousRegisters={previous.registers}
        />
        <MemoryViewer memory={current.memory} previousMemory={previous.memory} />
      </div>
    </main>
  );
}

export default Simulator;
