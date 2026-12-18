// owner: M7
// Hook tests

import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useSimulation } from '../hooks/useSimulation';
import { simulateCode, simulateFile } from '../services/simulationApi';

vi.mock('../services/simulationApi', () => ({
  simulateCode: vi.fn(),
  simulateFile: vi.fn(),
}));

const successResult = {
  success: true,
  instructions: [{ line: 1, op: 'ADDI', raw: 'ADDI R1, R0, 10' }],
  history: Array.from({ length: 7 }, (_, index) => ({
    cycle: index + 1,
    registers: { R1: index + 1 },
    memory: {},
  })),
  total_cycles: 7,
};

describe('useSimulation', () => {
  beforeEach(() => {
    vi.mocked(simulateCode).mockReset();
    vi.mocked(simulateFile).mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('starts with cycle 0, no result, and empty errors', () => {
    const { result } = renderHook(() => useSimulation());

    expect(result.current.currentCycle).toBe(0);
    expect(result.current.result).toBeNull();
    expect(result.current.errors).toEqual([]);
    expect(result.current.isPlaying).toBe(false);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.speed).toBe(500);
    expect(result.current.code).toContain('ADDI');
  });

  it('stores a successful result, clears errors and shows cycle 1', async () => {
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    const { result } = renderHook(() => useSimulation());

    await act(async () => {
      await result.current.runCode('ADDI R1, R0, 10');
    });

    expect(simulateCode).toHaveBeenCalledWith('ADDI R1, R0, 10', {
      forwarding: true,
      loadUseStall: true,
    });
    expect(result.current.result).toEqual(successResult);
    expect(result.current.errors).toEqual([]);
    expect(result.current.currentCycle).toBe(1);
    expect(result.current.isLoading).toBe(false);
  });

  it('stores errors and drops the previous result on failure', async () => {
    const errors = [{ line: 2, message: 'Unsupported instruction: MULT', type: 'parse' }];
    vi.mocked(simulateCode).mockResolvedValue({ success: false, errors });
    const { result } = renderHook(() => useSimulation());

    await act(async () => {
      await result.current.runCode('MULT R2, R1, R1');
    });

    expect(result.current.result).toBeNull();
    expect(result.current.errors).toEqual(errors);
    expect(result.current.currentCycle).toBe(0);
  });

  it('updates the code from an uploaded file and applies the response', async () => {
    const file = new File(['LW R2, 0(R0)'], 'program.asm');
    vi.mocked(simulateFile).mockResolvedValue(successResult);
    const { result } = renderHook(() => useSimulation());

    await act(async () => {
      await result.current.runFile(file);
    });

    expect(simulateFile).toHaveBeenCalledWith(file, {
      forwarding: true,
      loadUseStall: true,
    });
    expect(result.current.code).toBe('LW R2, 0(R0)');
    expect(result.current.result).toEqual(successResult);
  });

  it('clamps step() and back() at 1 and totalCycles', async () => {
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    const { result } = renderHook(() => useSimulation());
    await act(async () => {
      await result.current.runCode('code');
    });

    act(() => {
      for (let i = 0; i < 12; i += 1) result.current.step();
    });
    expect(result.current.currentCycle).toBe(7);

    act(() => {
      for (let i = 0; i < 12; i += 1) result.current.back();
    });
    expect(result.current.currentCycle).toBe(1);
  });

  it('reset() returns to cycle 1 and stops playback', async () => {
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    const { result } = renderHook(() => useSimulation());
    await act(async () => {
      await result.current.runCode('code');
    });

    act(() => {
      result.current.step();
      result.current.play();
    });
    expect(result.current.currentCycle).toBe(2);
    expect(result.current.isPlaying).toBe(true);

    act(() => {
      result.current.reset();
    });
    expect(result.current.currentCycle).toBe(1);
    expect(result.current.isPlaying).toBe(false);
  });

  it('play() advances cycles on the configured interval and stops at the end', async () => {
    vi.useFakeTimers();
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    const { result } = renderHook(() => useSimulation());
    await act(async () => {
      await result.current.runCode('code');
    });

    act(() => {
      result.current.setSpeed(100);
      result.current.play();
    });

    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(result.current.currentCycle).toBe(4);
    expect(result.current.isPlaying).toBe(true);

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(result.current.currentCycle).toBe(7);
    expect(result.current.isPlaying).toBe(false);
  });

  it('pause() and selectCycle() stop playback and clamp the selected cycle', async () => {
    vi.useFakeTimers();
    vi.mocked(simulateCode).mockResolvedValue(successResult);
    const { result } = renderHook(() => useSimulation());
    await act(async () => {
      await result.current.runCode('code');
    });

    act(() => {
      result.current.setSpeed(100);
      result.current.play();
    });
    act(() => {
      vi.advanceTimersByTime(100);
    });
    expect(result.current.currentCycle).toBe(2);

    act(() => {
      result.current.pause();
    });
    expect(result.current.isPlaying).toBe(false);

    act(() => {
      result.current.selectCycle(99);
    });
    expect(result.current.currentCycle).toBe(7);
    expect(result.current.isPlaying).toBe(false);

    act(() => {
      result.current.selectCycle(-5);
    });
    expect(result.current.currentCycle).toBe(1);
  });
});
