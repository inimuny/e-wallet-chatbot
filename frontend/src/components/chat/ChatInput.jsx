import React, { useRef, useEffect } from 'react';
import { ArrowUp, Loader2, ImagePlus, X } from 'lucide-react';

export function ChatInput({
  query,
  setQuery,
  selectedImage,
  setSelectedImage,
  isLoading,
  isSystemReady,
  initLoadingText,
  onSubmit,
}) {
  const fileInputRef = useRef(null);
  const textareaRef = useRef(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    if (query) {
      el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
    }
  }, [query]);

  const handleImageSelect = (file) => {
    if (!file || !file.type.startsWith('image/')) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      setSelectedImage({
        file,
        dataUrl: e.target.result,
        name: file.name,
      });
    };
    reader.readAsDataURL(file);
  };

  const handlePaste = (e) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.startsWith('image/')) {
        const file = items[i].getAsFile();
        if (file) {
          handleImageSelect(file);
          e.preventDefault();
          break;
        }
      }
    }
  };

  const removeImage = () => {
    setSelectedImage(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const canSend = (Boolean(query.trim()) || Boolean(selectedImage)) && !isLoading && isSystemReady;

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!canSend) return;
    onSubmit();
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (canSend) {
        onSubmit();
      }
    }
  };

  return (
    <footer className="composer-shell">
      <div className="composer-inner">
        {!isSystemReady && (
          <div className="init-loading-banner">
            <Loader2 className="spinner" size={14} />
            <span>{initLoadingText || 'Initializing system...'}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="composer-box">
          {selectedImage && (
            <div className="image-preview-strip">
              <div className="image-preview-chip">
                <div className="image-preview-thumbnail-wrap">
                  <img
                    src={selectedImage.dataUrl}
                    alt="Attachment preview"
                    className="image-preview-thumbnail"
                  />
                  <button
                    type="button"
                    className="image-preview-remove-btn"
                    onClick={removeImage}
                    title="Remove attachment"
                    aria-label="Remove attachment"
                  >
                    <X size={12} />
                  </button>
                </div>
                <div className="image-preview-meta">
                  <span className="image-preview-filename">
                    {selectedImage.name || 'Attached image'}
                  </span>
                  <span className="image-preview-hint">Ready to send</span>
                </div>
              </div>
            </div>
          )}

          <div className="composer-row">
            <input
              type="file"
              ref={fileInputRef}
              accept="image/*"
              style={{ display: 'none' }}
              onChange={(e) => {
                if (e.target.files && e.target.files[0]) {
                  handleImageSelect(e.target.files[0]);
                }
              }}
            />

            <button
              type="button"
              className="attach-btn"
              onClick={() => fileInputRef.current?.click()}
              disabled={isLoading || !isSystemReady}
              title="Attach image or paste from clipboard"
              aria-label="Attach image"
            >
              <ImagePlus size={18} />
            </button>

            <textarea
              ref={textareaRef}
              rows={1}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={handleKeyDown}
              onPaste={handlePaste}
              placeholder={
                selectedImage
                  ? 'Add a question about this image, or press Enter to send...'
                  : 'Ask about fees, plans, app guides, or paste a screenshot...'
              }
              disabled={isLoading}
            />

            <button
              type="submit"
              className="send-btn"
              disabled={!canSend}
              title={!isSystemReady ? 'System is initializing...' : 'Send message'}
              aria-label="Send message"
            >
              {isLoading ? <Loader2 className="spinner" size={17} /> : <ArrowUp size={17} />}
            </button>
          </div>
        </form>

        <p className="composer-hint">
          Enter to send · Shift+Enter for new line · Paste images directly
        </p>
      </div>
    </footer>
  );
}
