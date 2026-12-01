// owner: M7
// Client-side validation for .asm uploads before handing the file to the hook.

import { useState } from 'react';

const MAX_FILE_SIZE_BYTES = 100 * 1024;

export function FileUpload({ onFile, onUpload, disabled = false }) {
  const [validationError, setValidationError] = useState('');

  const handleChange = (event) => {
    const file = event.target.files?.[0] ?? null;
    event.target.value = '';
    setValidationError('');

    if (!file) return;

    if (!/\.asm$/i.test(file.name)) {
      setValidationError('Only .asm files are supported. Please choose an assembly file.');
      return;
    }

    if (file.size > MAX_FILE_SIZE_BYTES) {
      setValidationError('File is too large. The maximum size is 100KB.');
      return;
    }

    const handler = typeof onFile === 'function' ? onFile : onUpload;
    if (typeof handler === 'function') handler(file);
  };

  return (
    <div className="file-upload">
      <label className="file-upload__label">
        <span>Upload .asm file</span>
        <input
          type="file"
          accept=".asm"
          aria-label="Upload assembly file"
          onChange={handleChange}
          disabled={disabled}
        />
      </label>
      {validationError ? (
        <p className="file-upload__error" role="alert">
          {validationError}
        </p>
      ) : null}
    </div>
  );
}

export default FileUpload;
