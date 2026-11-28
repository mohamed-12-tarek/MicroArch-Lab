// owner: M7
// Renders backend/API errors. Renders nothing when there are no errors.

export function ErrorPanel({ errors = [] }) {
  const list = Array.isArray(errors) ? errors : [];
  if (list.length === 0) return null;

  return (
    <div className="error-panel" role="alert" aria-label="Simulation errors">
      <h2 className="error-panel__title">Errors</h2>
      <ul className="error-panel__list">
        {list.map((error, index) => {
          const hasLine = error?.line !== null && error?.line !== undefined && error?.line !== '';
          const message = error?.message ?? 'Unknown error';
          return (
            <li key={`${error?.line ?? 'no-line'}-${index}`} className="error-panel__item">
              {hasLine ? `Line ${error.line}: ${message}` : message}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default ErrorPanel;
