// owner: M7
// Reads an uploaded file's text without ever throwing. jsdom's Blob.text() is
// unreliable, so FileReader is used as a fallback.

export async function readFileText(file) {
  if (!file) return null;

  if (typeof file.text === 'function') {
    try {
      const text = await file.text();
      if (typeof text === 'string' && text.length > 0) return text;
    } catch {
      // fall through to FileReader
    }
  }

  if (typeof FileReader === 'function') {
    return new Promise((resolve) => {
      try {
        const reader = new FileReader();
        reader.onload = () =>
          resolve(typeof reader.result === 'string' ? reader.result : null);
        reader.onerror = () => resolve(null);
        reader.readAsText(file);
      } catch {
        resolve(null);
      }
    });
  }

  return null;
}
