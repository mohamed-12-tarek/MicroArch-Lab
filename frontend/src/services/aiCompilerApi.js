// owner: AI
// API client for POST /api/ai/compile (docs/api-contract.md §8).
// Like simulationApi.js this module NEVER throws: every failure becomes a
// `{ success: false, errors: [...] }` result the panel can render.

const REQUEST_TIMEOUT_MS = 120000; // the backend may make up to 6 LLM calls
const GENERIC_MESSAGE = 'Server connection failed or invalid request';

export function aiRequestError(message = GENERIC_MESSAGE) {
  return {
    success: false,
    assembly: null,
    hazards: [],
    warnings: [],
    verification: null,
    errors: [{ line: null, message, type: 'request' }],
  };
}

function isMockMode() {
  return import.meta.env?.VITE_USE_MOCK === 'true';
}

function normalize(data) {
  if (!data || typeof data !== 'object') return aiRequestError();

  const errors = Array.isArray(data.errors) ? data.errors : [];
  const success = data.success === true && typeof data.assembly === 'string';

  return {
    ...data,
    success,
    // Never expose assembly from a result that is not a success.
    assembly: success ? data.assembly : null,
    hazards: Array.isArray(data.hazards) ? data.hazards : [],
    warnings: Array.isArray(data.warnings) ? data.warnings : [],
    verification: data.verification && typeof data.verification === 'object' ? data.verification : null,
    errors:
      success || errors.length > 0
        ? errors
        : [{ line: null, message: GENERIC_MESSAGE, type: 'request' }],
  };
}

async function messageForFailure(response) {
  let detail = null;
  try {
    const body = await response.json();
    if (typeof body?.detail === 'string') detail = body.detail;
  } catch {
    // keep the generic message
  }

  if (response.status === 422) {
    return 'The request was rejected: check the language and keep the code under 4000 characters.';
  }
  if ((response.status === 502 || response.status === 503) && detail) return detail;
  return GENERIC_MESSAGE;
}

export async function compileSource({ sourceCode, language }) {
  if (isMockMode()) {
    return aiRequestError('The AI compiler needs the real back end; it is not available in mock mode.');
  }

  let timeoutId = null;
  try {
    const options = {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        source_code: typeof sourceCode === 'string' ? sourceCode : '',
        language,
      }),
    };

    if (typeof AbortController !== 'undefined') {
      const controller = new AbortController();
      timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
      options.signal = controller.signal;
    }

    const response = await fetch('/api/ai/compile', options);
    if (!response) return aiRequestError();
    if (response.ok !== true) return aiRequestError(await messageForFailure(response));

    try {
      return normalize(await response.json());
    } catch {
      return aiRequestError();
    }
  } catch {
    return aiRequestError();
  } finally {
    if (timeoutId !== null) clearTimeout(timeoutId);
  }
}
