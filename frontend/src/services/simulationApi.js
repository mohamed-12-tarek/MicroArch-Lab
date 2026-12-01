// owner: M7
// API client for the simulator. This module NEVER throws: every failure is
// converted into the standardized request-error response so the UI can render
// it through ErrorPanel instead of crashing.

import basicMock from '../mocks/simulate-success.json';
import loadUseMock from '../mocks/simulate-load-use.json';
import memoryMock from '../mocks/simulate-memory.json';
import errorMock from '../mocks/simulate-error.json';
import { readFileText } from '../utils/readFileText';

const REQUEST_ERROR_MESSAGE = 'Server connection failed or invalid request';
const REQUEST_TIMEOUT_MS = 10000;

export function requestError(message = REQUEST_ERROR_MESSAGE) {
  return {
    success: false,
    errors: [{ line: null, message, type: 'request' }],
  };
}

function isMockMode() {
  return import.meta.env?.VITE_USE_MOCK === 'true';
}

function clone(value) {
  try {
    return JSON.parse(JSON.stringify(value));
  } catch {
    return null;
  }
}

function selectMock(code = '') {
  const text = typeof code === 'string' ? code : '';

  if (/\bMULT\b/i.test(text)) return clone(errorMock);
  // load_use.asm reads a value it just loaded (LW followed by an ADD) and is
  // the only mock with a stall; a plain LW/SW program has no dependency.
  if (/\bLW\b/i.test(text) && /\bADD\b/i.test(text)) return clone(loadUseMock);
  if (/\b(LW|SW)\b/i.test(text)) return clone(memoryMock);
  return clone(basicMock);
}

function normalizeResponse(data) {
  if (!data || typeof data !== 'object') return requestError();

  const errors = Array.isArray(data.errors) ? data.errors : [];

  if (data.success === false) {
    return { ...data, success: false, errors };
  }

  if (data.success !== true) return requestError();

  const history = Array.isArray(data.history) ? data.history : [];
  const total = Number(data.total_cycles);

  return {
    ...data,
    success: true,
    errors,
    instructions: Array.isArray(data.instructions) ? data.instructions : [],
    history,
    total_cycles: Number.isFinite(total) ? total : history.length,
  };
}

async function postRequest(url, buildOptions) {
  let controller = null;
  let timeoutId = null;

  try {
    const options = buildOptions();

    if (typeof AbortController !== 'undefined' && typeof setTimeout === 'function') {
      controller = new AbortController();
      timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
      options.signal = controller.signal;
    }

    const response = await fetch(url, options);

    if (!response || response.ok !== true) return requestError();

    let data;
    try {
      data = await response.json();
    } catch {
      return requestError();
    }

    return normalizeResponse(data);
  } catch {
    return requestError();
  } finally {
    if (timeoutId !== null && typeof clearTimeout === 'function') {
      clearTimeout(timeoutId);
    }
  }
}

export async function simulateCode(code) {
  if (isMockMode()) {
    const mock = selectMock(code);
    return mock ?? requestError();
  }

  return postRequest('/api/simulate', () => ({
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: typeof code === 'string' ? code : '' }),
  }));
}

export async function simulateFile(file) {
  if (!file) return requestError();

  if (isMockMode()) {
    const text = await readFileText(file);
    const mock = selectMock(text ?? '');
    return mock ?? requestError();
  }

  return postRequest('/api/simulate/upload', () => {
    const formData = new FormData();
    if (file) formData.append('file', file);
    return { method: 'POST', body: formData };
  });
}
