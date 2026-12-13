import { useState, useRef, useEffect, useCallback } from 'react';

export function useAutoScroll(dependencies = []) {
  const containerRef = useRef(null);
  const bottomAnchorRef = useRef(null);
  const [autoScroll, setAutoScroll] = useState(true);

  const handleScroll = useCallback(() => {
    if (!containerRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = containerRef.current;
    const isNearBottom = scrollHeight - scrollTop - clientHeight < 100;
    setAutoScroll(isNearBottom);
  }, []);

  const scrollToBottom = useCallback((smooth = false) => {
    bottomAnchorRef.current?.scrollIntoView({
      behavior: smooth ? 'smooth' : 'auto',
    });
  }, []);

  useEffect(() => {
    if (autoScroll) {
      scrollToBottom(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...dependencies, autoScroll, scrollToBottom]);

  return {
    containerRef,
    bottomAnchorRef,
    autoScroll,
    setAutoScroll,
    handleScroll,
    scrollToBottom,
  };
}
