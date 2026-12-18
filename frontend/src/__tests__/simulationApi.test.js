// owner: M7
// API client tests

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { simulateCode, simulateFile } from '../services/simulationApi';

const successResponse = {
  success: true,
  instructions: [{ line: 1, op: 'ADDI', raw: 'ADDI R1, R0, 10' }],
  history: [{ cycle: 1, registers: { R1: 10 }, memory: {} }],
  total_cycles: 1,
};

function jsonResponse(data, ok = true) {
  return { ok, status: ok ? 200 : 400, json: vi.fn().mockResolvedValue(data) };
}

describe('simulationApi', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
    // Force real-request mode so these tests are independent of the shell env.
    vi.stubEnv('VITE_USE_MOCK', 'false');
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it('posts code to /api/simulate and returns the successful response', async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse(successResponse));

    const result = await simulateCode('ADDI R1, R0, 10');

    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, options] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe('/api/simulate');
    expect(options.method).toBe('POST');
    expect(options.headers).toMatchObject({ 'Content-Type': 'application/json' });
    expect(JSON.parse(options.body)).toEqual({ code: 'ADDI R1, R0, 10' });

    expect(result.success).toBe(true);
    expect(result.total_cycles).toBe(1);
    expect(result.instructions).toEqual(successResponse.instructions);
    expect(result.history).toEqual(successResponse.history);
  });

  it('passes through a success:false parse error with an errors array', async () => {
    const parseError = {
      success: false,
      errors: [{ line: 2, message: 'Unsupported instruction: MULT', type: 'parse' }],
    };
    vi.mocked(fetch).mockResolvedValue(jsonResponse(parseError));

    const result = await simulateCode('MULT R2, R1, R1');

    expect(result).toEqual(parseError);
    expect(Array.isArray(result.errors)).toBe(true);
  });

  it('returns a standardized request error when fetch rejects', async () => {
    vi.mocked(fetch).mockRejectedValue(new Error('network down'));

    const result = await simulateCode('ADDI R1, R0, 1');

    expect(result).toEqual({
      success: false,
      errors: [
        {
          line: null,
          message: 'Server connection failed or invalid request',
          type: 'request',
        },
      ],
    });
  });

  it('returns a request error for non-OK HTTP responses even with a JSON body', async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse({ detail: 'too large' }, false));

    const result = await simulateCode('ADDI R1, R0, 1');

    expect(result.success).toBe(false);
    expect(result.errors[0].type).toBe('request');
    expect(fetch).toHaveBeenCalled();
  });

  it('returns a request error when the response is not valid JSON', async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: vi.fn().mockRejectedValue(new SyntaxError('not json')),
    });

    const result = await simulateCode('ADDI R1, R0, 1');

    expect(result.success).toBe(false);
    expect(result.errors[0].type).toBe('request');
  });

  it('posts the selected file as FormData on the file field', async () => {
    const file = new File(['ADDI R1, R0, 5'], 'program.asm', { type: 'text/plain' });
    vi.mocked(fetch).mockResolvedValue(jsonResponse(successResponse));

    const result = await simulateFile(file);

    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, options] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe('/api/simulate/upload');
    expect(options.method).toBe('POST');
    expect(options.body).toBeInstanceOf(FormData);
    expect(options.body.get('file')).toBe(file);
    expect(result.success).toBe(true);
  });

  it('sends the pipeline switches in the body and on upload', async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse(successResponse));

    await simulateCode('ADDI R1, R0, 10', { forwarding: false, loadUseStall: false });
    expect(JSON.parse(vi.mocked(fetch).mock.calls[0][1].body)).toEqual({
      code: 'ADDI R1, R0, 10',
      forwarding: false,
      load_use_stall: false,
    });

    const file = new File(['ADDI R1, R0, 5'], 'program.asm', { type: 'text/plain' });
    await simulateFile(file, { forwarding: false, loadUseStall: true });
    expect(vi.mocked(fetch).mock.calls[1][0]).toBe(
      '/api/simulate/upload?forwarding=false&load_use_stall=true',
    );
  });

  it('does not throw and returns a request error when FormData cannot be built', async () => {
    const result = await simulateFile(undefined);

    expect(fetch).not.toHaveBeenCalled();
    expect(result.success).toBe(false);
    expect(result.errors[0].type).toBe('request');
  });

  describe('mock mode', () => {
    beforeEach(() => {
      vi.stubEnv('VITE_USE_MOCK', 'true');
    });

    it('returns the 7-cycle basic mock without calling fetch', async () => {
      const result = await simulateCode('ADDI R1, R0, 10\nADDI R2, R0, 20\nADD R3, R1, R2');

      expect(fetch).not.toHaveBeenCalled();
      expect(result.success).toBe(true);
      expect(result.total_cycles).toBe(7);
      expect(result.history).toHaveLength(7);
    });

    it('returns the 9-cycle load-use mock for programs that read a loaded value', async () => {
      const result = await simulateCode('LW R2, 0(R0)\nADD R3, R2, R2');

      expect(result.total_cycles).toBe(9);
      expect(result.stall_count).toBe(1);
      expect(result.history[8].memory).toEqual({ '0': 40 });
    });

    it('returns a parse error for unsupported instructions such as MULT', async () => {
      const result = await simulateCode('ADDI R1, R0, 5\nMULT R2, R1, R1');

      expect(result.success).toBe(false);
      expect(result.errors).toEqual([
        { line: 2, message: 'Unsupported instruction: MULT', type: 'parse' },
      ]);
    });

    it('reads uploaded file text to pick the right mock', async () => {
      const file = new File(['SW R1, 0(R0)\nLW R2, 0(R0)'], 'mem.asm');

      const result = await simulateFile(file);

      expect(fetch).not.toHaveBeenCalled();
      // memory.asm: SW then LW, no dependency -> the 8-cycle memory mock.
      expect(result.total_cycles).toBe(8);
    });
  });
});
