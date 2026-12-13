import React, { useState, useRef, useEffect } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';

export const SystemLogBlock = React.memo(function SystemLogBlock({
  logs,
  isFinished,
  hasStartedThinking,
}) {
  const [isOpen, setIsOpen] = useState(true);
  const prevStarted = useRef(hasStartedThinking);

  useEffect(() => {
    if (isFinished) {
      setIsOpen(false);
    }
  }, [isFinished]);

  useEffect(() => {
    if (!prevStarted.current && hasStartedThinking) {
      setIsOpen(false);
    }
    prevStarted.current = hasStartedThinking;
  }, [hasStartedThinking]);

  if (!logs || logs.length === 0) return null;

  return (
    <div className="disclosure-block">
      <button
        type="button"
        className="disclosure-trigger"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
      >
        {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <span>System activity ({logs.length})</span>
      </button>

      {isOpen && (
        <div className="disclosure-body disclosure-logs">
          {logs.map((log, i) => (
            <div key={i} className="log-item">
              {log}
            </div>
          ))}
        </div>
      )}
    </div>
  );
});
