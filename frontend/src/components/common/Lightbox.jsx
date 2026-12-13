import React, { useEffect } from 'react';
import { X } from 'lucide-react';

export function Lightbox({ image, onClose }) {
  useEffect(() => {
    if (!image) return undefined;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [image, onClose]);

  if (!image) return null;

  return (
    <div className="lightbox-overlay" onClick={onClose}>
      <div className="lightbox-content" onClick={(e) => e.stopPropagation()}>
        <button
          type="button"
          className="lightbox-close-btn"
          onClick={onClose}
          title="Close preview"
          aria-label="Close preview"
        >
          <X size={16} />
        </button>
        <img src={image} alt="Full-size preview" className="lightbox-image" />
      </div>
    </div>
  );
}
