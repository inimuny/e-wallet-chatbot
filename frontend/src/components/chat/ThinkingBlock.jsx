import React, { useState, useRef, useEffect } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { MarkdownRenderer } from '../common/MarkdownRenderer';

export const ThinkingBlock = React.memo(function ThinkingBlock({ thinking, isFinished }) {
  const [isOpen, setIsOpen] = useState(!isFinished);
  const prevFinished = useRef(isFinished);

  useEffect(() => {
    if (prevFinished.current && !isFinished) {
      setIsOpen(true);
    }
    if (!prevFinished.current && isFinished) {
      setIsOpen(false);
    }
    prevFinished.current = isFinished;
  }, [isFinished]);

  if (!thinking) return null;

  return (
    <div className="disclosure-block">
      <button
        type="button"
        className="disclosure-trigger"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
      >
        {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <span>{!isFinished ? 'Reasoning...' : 'Reasoning'}</span>
        {!isFinished && <span className="live-dot" aria-hidden="true" />}
      </button>

      {isOpen && (
        <div className="disclosure-body">
          <MarkdownRenderer content={thinking} />
        </div>
      )}
    </div>
  );
});
