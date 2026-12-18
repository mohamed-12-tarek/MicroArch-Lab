// owner: AI
import { afterEach, describe, expect, it, vi } from 'vitest';
import { compileSource } from '../services/aiCompilerApi';

const OK = {
  success: true,
  assembly: 'ADD R3, R1, R2',
  cycles_before: 5,
  cycles_after: 5,
  stalls_before: 0,
  stalls_after: 0,
  hazards: [],
  verification: { status: 'passed', reason: null, cases_checked: 7 },
  errors: [],
  warnings: [],
};

function respond(body, init = {}) {
  const status = init.status ?? 200;
  return vi.fn().mockResolvedValue({ ok: status >= 200 && status < 300, status, json: async () => body });
}

describe('compileSource', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it('posts source_code and language to /api/ai/compile', async () => {
    const fetchMock = respond(OK);
    vi.stubGlobal('fetch', fetchMock);

    const result = await compileSource({ sourceCode: 'def f(a, b): return a + b', language: 'python' });

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/ai/compile');
    expect(options.method).toBe('POST');
    expect(JSON.parse(options.body)).toEqual({
      source_code: 'def f(a, b): return a + b',
      language: 'python',
    });
    expect(result.success).toBe(true);
    expect(result.assembly).toBe('ADD R3, R1, R2');
  });

  it('keeps a failed result and never exposes assembly from it', async () => {
    vi.stubGlobal(
      'fetch',
      respond({
        success: false,
        assembly: 'ADD R1, R1, R1',
        verification: { status: 'failed', reason: 'Case 1 mismatch', cases_checked: 0 },
        errors: [{ line: null, message: 'does not match', type: 'verification' }],
      }),
    );

    const result = await compileSource({ sourceCode: 'x', language: 'c' });

    expect(result.success).toBe(false);
    expect(result.assembly).toBeNull();
    expect(result.errors[0].type).toBe('verification');
    expect(result.hazards).toEqual([]);
  });

  it('turns a network failure into a request error instead of throwing', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
    const result = await compileSource({ sourceCode: 'x', language: 'python' });
    expect(result.success).toBe(false);
    expect(result.errors[0]).toMatchObject({ type: 'request' });
  });

  it('shows the backend message for 503 (not configured)', async () => {
    vi.stubGlobal('fetch', respond({ detail: 'AI compiler is not configured: set X' }, { status: 503 }));
    const result = await compileSource({ sourceCode: 'x', language: 'python' });
    expect(result.errors[0].message).toBe('AI compiler is not configured: set X');
  });

  it('explains a 422', async () => {
    vi.stubGlobal('fetch', respond({ detail: [{ msg: 'bad' }] }, { status: 422 }));
    const result = await compileSource({ sourceCode: 'x', language: 'python' });
    expect(result.errors[0].message).toMatch(/4000 characters/);
  });

  it('treats a success without assembly as an error', async () => {
    vi.stubGlobal('fetch', respond({ success: true, assembly: null }));
    const result = await compileSource({ sourceCode: 'x', language: 'python' });
    expect(result.success).toBe(false);
    expect(result.errors.length).toBeGreaterThan(0);
  });

  it('does not call the network in mock mode', async () => {
    vi.stubEnv('VITE_USE_MOCK', 'true');
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const result = await compileSource({ sourceCode: 'x', language: 'python' });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(result.errors[0].message).toMatch(/mock mode/);
  });
});
