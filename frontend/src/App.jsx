import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Loader2 } from 'lucide-react';
import { ChatHeader } from './components/chat/ChatHeader';
import { EmptyState } from './components/chat/EmptyState';
import { MessageItem } from './components/chat/MessageItem';
import { ChatInput } from './components/chat/ChatInput';
import { Lightbox } from './components/common/Lightbox';
import { useAutoScroll } from './hooks/useAutoScroll';
import { readSSEStream } from './utils/sseReader';
import { fetchInitStream, fetchQueryStream } from './api/chatApi';
import './App.css';

function createNewSessionId() {
  const newId = `session_${Date.now()}_${Math.random().toString(36).substring(2, 8)}`;
  try {
    sessionStorage.setItem('ewallet_session_id', newId);
  } catch {
    // Ignore storage errors
  }
  return newId;
}

function getOrCreateSessionId() {
  try {
    const saved = sessionStorage.getItem('ewallet_session_id');
    if (saved) return saved;
  } catch {
    // Ignore storage errors
  }
  return createNewSessionId();
}

export default function App() {
  const [sessionId, setSessionId] = useState(getOrCreateSessionId);
  const [query, setQuery] = useState('');
  const [selectedImage, setSelectedImage] = useState(null);
  const [lightboxImage, setLightboxImage] = useState(null);

  const [messages, setMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [systemStatus, setSystemStatus] = useState('');

  const [isSystemReady, setIsSystemReady] = useState(false);
  const [loadedComponents, setLoadedComponents] = useState([]);
  const [initLoadingText, setInitLoadingText] = useState('Connecting to server...');

  const activeAbortControllerRef = useRef(null);

  const {
    containerRef,
    bottomAnchorRef,
    setAutoScroll,
    handleScroll,
    scrollToBottom,
  } = useAutoScroll([messages, systemStatus, loadedComponents, initLoadingText]);

  useEffect(() => {
    let isMounted = true;
    const abortController = new AbortController();

    const connectInitStream = async () => {
      try {
        const response = await fetchInitStream(abortController.signal);
        await readSSEStream(
          response,
          ({ event, data }) => {
            if (!isMounted) return;
            if (event === 'loading') {
              setInitLoadingText(data.text);
            } else if (event === 'loaded') {
              if (data.component) {
                setLoadedComponents((prev) =>
                  prev.includes(data.component) ? prev : [...prev, data.component]
                );
              }
            } else if (event === 'complete') {
              setIsSystemReady(true);
              setInitLoadingText('');
            } else if (event === 'error') {
              setInitLoadingText(`Error: ${data.text}`);
            }
          },
          abortController.signal
        );
      } catch (err) {
        if (!isMounted || abortController.signal.aborted) return;
        console.warn('Init stream connection error:', err);
        setInitLoadingText('Connecting to server...');
        setTimeout(() => {
          if (isMounted && !abortController.signal.aborted) {
            connectInitStream();
          }
        }, 2000);
      }
    };

    connectInitStream();

    return () => {
      isMounted = false;
      abortController.abort();
    };
  }, []);

  const sendQuery = useCallback(
    async (textToSend, imageToSend = null) => {
      if ((!textToSend.trim() && !imageToSend) || isLoading || !isSystemReady) return;

      const userMessage = {
        id: `user_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
        role: 'user',
        content: textToSend.trim(),
        image: imageToSend,
      };

      const assistantMessageId = `asst_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`;
      const assistantMessage = {
        id: assistantMessageId,
        role: 'assistant',
        thinking: '',
        content: '',
        rawContent: '',
        stats: null,
        logs: [],
        isFinished: false,
        isThinking: false,
      };

      setMessages((prev) => [...prev, userMessage, assistantMessage]);
      setIsLoading(true);
      setSystemStatus('Preparing response...');
      setAutoScroll(true);
      setTimeout(() => scrollToBottom(true), 80);

      const abortController = new AbortController();
      activeAbortControllerRef.current = abortController;

      try {
        const response = await fetchQueryStream(
          { query: textToSend, image: imageToSend, sessionId },
          abortController.signal
        );

        await readSSEStream(
          response,
          ({ event, data }) => {
            setMessages((prev) => {
              const idx = prev.findIndex((m) => m.id === assistantMessageId);
              if (idx === -1) return prev;

              const target = { ...prev[idx] };

              if (event === 'status') {
                setSystemStatus(data.text);
                target.logs = [...(target.logs || []), data.text];
              } else if (event === 'thinking') {
                if (data.text) setSystemStatus('');
                target.thinking = (target.thinking || '') + data.text;
                target.isThinking = true;
              } else if (event === 'token') {
                if (data.text) setSystemStatus('');
                target.content = (target.content || '') + data.text;
                target.rawContent = (target.rawContent || '') + data.text;
                target.isThinking = false;
              } else if (event === 'stats') {
                target.stats = data.text;
              }

              const next = [...prev];
              next[idx] = target;
              return next;
            });
          },
          abortController.signal
        );
      } catch (error) {
        if (!abortController.signal.aborted) {
          console.error('Fetch error:', error);
          const errMsg = `Request failed: ${error.message}`;
          setSystemStatus(errMsg);
          setMessages((prev) => {
            const idx = prev.findIndex((m) => m.id === assistantMessageId);
            if (idx === -1) return prev;
            const target = { ...prev[idx] };
            if (!target.content) {
              target.content = errMsg;
            }
            const next = [...prev];
            next[idx] = target;
            return next;
          });
        }
      } finally {
        setIsLoading(false);
        activeAbortControllerRef.current = null;
        setMessages((prev) => {
          const idx = prev.findIndex((m) => m.id === assistantMessageId);
          if (idx === -1) return prev;
          const next = [...prev];
          next[idx] = { ...next[idx], isFinished: true, isThinking: false };
          return next;
        });
      }
    },
    [isLoading, isSystemReady, sessionId, setAutoScroll, scrollToBottom]
  );

  const handleSubmit = useCallback(() => {
    const currentText = query.trim();
    const currentImage = selectedImage ? selectedImage.dataUrl : null;
    setSelectedImage(null);
    setQuery('');
    sendQuery(currentText, currentImage);
  }, [query, selectedImage, sendQuery]);

  const handleNewChat = useCallback(() => {
    if (activeAbortControllerRef.current) {
      activeAbortControllerRef.current.abort();
      activeAbortControllerRef.current = null;
    }
    setMessages([]);
    setQuery('');
    setSelectedImage(null);
    setSystemStatus('');
    setIsLoading(false);
    setSessionId(createNewSessionId());
  }, []);

  return (
    <div className="app-shell">
      <ChatHeader
        isSystemReady={isSystemReady}
        loadedComponents={loadedComponents}
        initLoadingText={initLoadingText}
        hasMessages={messages.length > 0}
        onNewChat={handleNewChat}
      />

      <main className="chat-scroll" ref={containerRef} onScroll={handleScroll}>
        <div className="chat-column">
          {messages.length === 0 ? (
            <EmptyState
              isSystemReady={isSystemReady}
              initLoadingText={initLoadingText}
              loadedCount={loadedComponents.length}
              onSelectPrompt={(prompt) => sendQuery(prompt)}
            />
          ) : (
            <>
              {messages.map((msg) => (
                <MessageItem
                  key={msg.id}
                  message={msg}
                  onImageClick={setLightboxImage}
                />
              ))}

              {isLoading && systemStatus && (
                <div className="status-indicator">
                  <Loader2 className="spinner" size={14} />
                  <span>{systemStatus}</span>
                </div>
              )}
            </>
          )}
          <div ref={bottomAnchorRef} />
        </div>
      </main>

      <ChatInput
        query={query}
        setQuery={setQuery}
        selectedImage={selectedImage}
        setSelectedImage={setSelectedImage}
        isLoading={isLoading}
        isSystemReady={isSystemReady}
        initLoadingText={initLoadingText}
        onSubmit={handleSubmit}
      />

      <Lightbox image={lightboxImage} onClose={() => setLightboxImage(null)} />
    </div>
  );
}
