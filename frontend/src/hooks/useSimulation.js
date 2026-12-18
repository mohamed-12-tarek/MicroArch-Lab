// owner: M7
// All simulation state + playback controls. Stepping only moves an index into
// the history array provided by the backend; no processor logic is performed.

import { useCallback, useEffect, useState } from 'react';
import { simulateCode, simulateFile } from '../services/simulationApi';
import { DEFAULT_CODE } from '../constants/examples';
import { readFileText } from '../utils/readFileText';

const DEFAULT_SPEED_MS = 500;

// Cycle 0 means "no simulation loaded yet"; a positive cycle is the 1-based
// cycle whose snapshot is on screen, so the controls, the timeline highlight
// and the register/memory viewers always describe the same cycle.
function clampCycle(cycle, totalCycles) {
  const total = Math.max(Number(totalCycles) || 0, 0);
  const minimum = total > 0 ? 1 : 0;
  const value = Number(cycle);
  if (!Number.isFinite(value)) return minimum;
  return Math.min(Math.max(Math.trunc(value), minimum), total);
}

export function useSimulation() {
  const [code, setCode] = useState(DEFAULT_CODE);
  const [result, setResult] = useState(null);
  const [errors, setErrors] = useState([]);
  const [currentCycle, setCurrentCycle] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeedState] = useState(DEFAULT_SPEED_MS);
  const [isLoading, setIsLoading] = useState(false);
  const [forwarding, setForwarding] = useState(true);
  const [loadUseStall, setLoadUseStall] = useState(true);

  const totalCycles = Number(result?.total_cycles) || 0;

  const applyResponse = useCallback((response) => {
    setIsPlaying(false);

    if (response?.success === true) {
      setResult(response);
      setErrors([]);
      // Show the first cycle straight away (0 only when there is nothing to show).
      setCurrentCycle(Number(response?.total_cycles) > 0 ? 1 : 0);
      return;
    }

    setResult(null);
    setErrors(Array.isArray(response?.errors) ? response.errors : []);
    setCurrentCycle(0);
  }, []);

  const runCode = useCallback(
    async (codeToRun) => {
      const nextCode = typeof codeToRun === 'string' ? codeToRun : code;
      setIsLoading(true);
      setIsPlaying(false);
      setCurrentCycle(0);
      setErrors([]);
      setCode(nextCode);

      try {
        applyResponse(await simulateCode(nextCode, { forwarding, loadUseStall }));
      } finally {
        setIsLoading(false);
      }
    },
    [applyResponse, code, forwarding, loadUseStall],
  );

  const runFile = useCallback(
    async (file) => {
      setIsLoading(true);
      setIsPlaying(false);
      setCurrentCycle(0);
      setErrors([]);

      try {
        const text = await readFileText(file);
        if (typeof text === 'string') setCode(text);
        applyResponse(await simulateFile(file, { forwarding, loadUseStall }));
      } finally {
        setIsLoading(false);
      }
    },
    [applyResponse, forwarding, loadUseStall],
  );

  const step = useCallback(() => {
    setCurrentCycle((previous) => clampCycle(previous + 1, totalCycles));
  }, [totalCycles]);

  const back = useCallback(() => {
    setCurrentCycle((previous) => clampCycle(previous - 1, totalCycles));
  }, [totalCycles]);

  const reset = useCallback(() => {
    setIsPlaying(false);
    setCurrentCycle(totalCycles > 0 ? 1 : 0);
  }, [totalCycles]);

  const play = useCallback(() => {
    setIsPlaying(true);
  }, []);

  const pause = useCallback(() => {
    setIsPlaying(false);
  }, []);

  const selectCycle = useCallback(
    (cycle) => {
      setIsPlaying(false);
      setCurrentCycle(clampCycle(cycle, totalCycles));
    },
    [totalCycles],
  );

  const setSpeed = useCallback((newSpeed) => {
    const value = Number(newSpeed);
    if (Number.isFinite(value) && value > 0) setSpeedState(value);
  }, []);

  useEffect(() => {
    if (!isPlaying || totalCycles <= 0) return undefined;

    const intervalId = setInterval(() => {
      setCurrentCycle((previous) => clampCycle(previous + 1, totalCycles));
    }, speed);

    return () => clearInterval(intervalId);
  }, [isPlaying, speed, totalCycles]);

  useEffect(() => {
    if (isPlaying && totalCycles > 0 && currentCycle >= totalCycles) {
      setIsPlaying(false);
    }
  }, [currentCycle, totalCycles, isPlaying]);

  return {
    code,
    setCode,
    result,
    errors,
    currentCycle,
    isPlaying,
    speed,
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
    setSpeed,
  };
}

export default useSimulation;
