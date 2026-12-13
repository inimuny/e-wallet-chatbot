import React from 'react';
import { CreditCard, Smartphone, Compass, Clock, Loader2 } from 'lucide-react';

const STARTER_PROMPTS = [
  {
    icon: CreditCard,
    title: 'Service Fees',
    prompt: 'What are the transfer and withdrawal service fees?',
  },
  {
    icon: Smartphone,
    title: 'Telecom Plans',
    prompt: 'Recommend 4G data plans under 100,000 VND per month.',
  },
  {
    icon: Compass,
    title: 'App Guide',
    prompt: 'How do I top up a mobile phone in the app?',
  },
  {
    icon: Clock,
    title: 'Transactions',
    prompt: 'Show my recent transaction history.',
  },
];

export const EmptyState = React.memo(function EmptyState({
  isSystemReady,
  initLoadingText,
  loadedCount,
  onSelectPrompt,
}) {
  return (
    <section className="empty-state">
      <div className="empty-state-header">
        <h2>EWallet Chatbot</h2>
        <p>
          Ask about service fees, mobile plans, app walkthroughs, transactions, or attach a
          screenshot.
        </p>

        {!isSystemReady && (
          <div className="empty-init-status">
            <Loader2 size={14} className="spinner" />
            <span>
              {initLoadingText || 'Connecting to server...'}
              {loadedCount > 0 ? ` (${loadedCount} loaded)` : ''}
            </span>
          </div>
        )}
      </div>

      <div className="starter-grid">
        {STARTER_PROMPTS.map(({ icon: Icon, title, prompt }) => (
          <button
            key={title}
            type="button"
            className="starter-card"
            disabled={!isSystemReady}
            onClick={() => onSelectPrompt(prompt)}
          >
            <div className="starter-card-top">
              <span className="starter-icon">
                <Icon size={15} />
              </span>
              <span className="starter-title">{title}</span>
            </div>
            <span className="starter-prompt">{prompt}</span>
          </button>
        ))}
      </div>
    </section>
  );
});
