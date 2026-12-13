import React from 'react';
import { SystemLogBlock } from './SystemLogBlock';
import { ThinkingBlock } from './ThinkingBlock';
import { MarkdownRenderer } from '../common/MarkdownRenderer';
import { parseMessage } from '../../utils/messageParser';

export const MessageItem = React.memo(function MessageItem({ message, onImageClick }) {
  if (message.role === 'user') {
    return (
      <div className="message-row user-row">
        <div className="user-message">
          {message.image && (
            <div className="user-image-container">
              <img
                src={message.image}
                alt="User attachment"
                className="user-attached-image"
                onClick={() => onImageClick?.(message.image)}
                title="Click to view full size"
              />
            </div>
          )}
          {message.content && <MarkdownRenderer content={message.content} />}
        </div>
      </div>
    );
  }

  const hasDirectContent = message.content !== undefined && message.content !== '';
  const hasDirectThinking = message.thinking !== undefined && message.thinking !== '';
  let thinkingText = message.thinking || null;
  let answerContent = message.content || '';
  let isThinkingFinished =
    !message.isThinking || message.isFinished || Boolean(answerContent && answerContent.trim());

  if (!hasDirectContent && !hasDirectThinking && message.rawContent) {
    const parsed = parseMessage(message.rawContent);
    thinkingText = parsed.thinking;
    answerContent = parsed.content;
    isThinkingFinished = parsed.isThinkingFinished;
  }

  const hasStartedThinking = Boolean(thinkingText);

  return (
    <article className="message-row assistant-row">
      <div className="assistant-message">
        <div className="assistant-meta">
          <span className="assistant-label">EWallet Chatbot</span>
          {!message.isFinished && <span className="live-dot" aria-hidden="true" />}
        </div>

        <SystemLogBlock
          logs={message.logs}
          isFinished={message.isFinished}
          hasStartedThinking={hasStartedThinking}
        />
        <ThinkingBlock thinking={thinkingText} isFinished={isThinkingFinished} />
        <MarkdownRenderer content={answerContent} />
        {message.stats && <div className="stats-block">{message.stats.trim()}</div>}
      </div>
    </article>
  );
});
