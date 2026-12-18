// owner: M7
// "Why this cycle?" card: explains the selected cycle in short sentences.

import React from 'react';
import { buildCycleExplanation } from '../utils/explain';

const TAGS = {
  stall: 'Stall',
  forward: 'Forward',
  branch: 'Branch',
  writeback: 'WB',
  memory: 'Memory',
  info: 'Note',
};

export default function CycleExplanation({ snapshot, previousSnapshot, currentCycle = 0 }) {
  if (!snapshot) return null;

  const items = buildCycleExplanation(snapshot, previousSnapshot);
  const cycle = currentCycle || snapshot.cycle || 0;

  return (
    <section className="m6-card cycle-explain" aria-label="Cycle explanation">
      <header className="m6-card-header">
        <div>
          <h2 className="m6-card-title">Why this cycle?</h2>
          <span className="m6-card-subtitle">
            What happens in cycle {cycle}
          </span>
        </div>
      </header>
      <ul className="cycle-explain__list">
        {items.map((item, index) => (
          <li key={index} className={`cycle-explain__item cycle-explain__item--${item.kind}`}>
            <span className="cycle-explain__tag">{TAGS[item.kind] || 'Note'}</span>
            <span className="cycle-explain__text">{item.text}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
