import React, { useState, useRef, useEffect } from 'react';
import { Wallet, Check, Plus, Loader2 } from 'lucide-react';

export const ChatHeader = React.memo(function ChatHeader({
  isSystemReady,
  loadedComponents,
  initLoadingText,
  hasMessages,
  onNewChat,
}) {
  const [isStatusOpen, setIsStatusOpen] = useState(false);
  const popoverWrapRef = useRef(null);

  useEffect(() => {
    if (!isStatusOpen) return undefined;
    const handleOutsideClick = (e) => {
      if (popoverWrapRef.current && !popoverWrapRef.current.contains(e.target)) {
        setIsStatusOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, [isStatusOpen]);

  return (
    <header className="chat-header">
      <div className="chat-header-inner">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <Wallet size={15} />
          </div>
          <span className="brand-title">EWallet Chatbot</span>
        </div>

        <div className="header-actions">
          <div className="status-popover-wrap" ref={popoverWrapRef}>
            <button
              type="button"
              className="status-pill"
              onClick={() => setIsStatusOpen((prev) => !prev)}
              aria-expanded={isStatusOpen}
              title="System status"
            >
              <span
                className={`status-dot ${isSystemReady ? 'status-dot-ready' : 'status-dot-loading'}`}
              />
              <span>{isSystemReady ? 'Ready' : 'Initializing'}</span>
            </button>

            {isStatusOpen && (
              <div className="status-popover" role="dialog" aria-label="System initialization status">
                <div className="status-popover-head">
                  <span>System components</span>
                  <span className="status-popover-state">
                    {isSystemReady ? 'Online' : 'Loading'}
                  </span>
                </div>

                {!isSystemReady && initLoadingText && (
                  <div className="status-popover-loading">
                    <Loader2 size={13} className="spinner" />
                    <span>{initLoadingText}</span>
                  </div>
                )}

                {loadedComponents.length > 0 ? (
                  <ul className="status-component-list">
                    {loadedComponents.map((comp) => (
                      <li key={comp} className="status-component-item">
                        <Check size={13} className="status-check-icon" />
                        <span>{comp}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="status-popover-empty">Waiting for backend...</p>
                )}
              </div>
            )}
          </div>

          {hasMessages && (
            <button
              type="button"
              className="new-chat-btn"
              onClick={onNewChat}
              title="Start a new conversation"
            >
              <Plus size={15} />
              <span>New chat</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
});
