import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkMath from 'remark-math';
import remarkGfm from 'remark-gfm';
import rehypeKatex from 'rehype-katex';

const renderWithLineBreaks = (children) => {
  if (typeof children === 'string') {
    if (!children.includes('<br>') && !children.includes('<br/>') && !children.includes('<br />')) {
      return children;
    }
    const parts = children.split(/<br\s*\/?>/gi);
    return parts.map((part, idx) => (
      <React.Fragment key={idx}>
        {idx > 0 && <br />}
        {part}
      </React.Fragment>
    ));
  }
  if (Array.isArray(children)) {
    return children.map((child, idx) => (
      <React.Fragment key={idx}>{renderWithLineBreaks(child)}</React.Fragment>
    ));
  }
  return children;
};

const markdownComponents = {
  table: ({ children, ...props }) => (
    <div className="table-scroll">
      <table {...props}>{children}</table>
    </div>
  ),
  td: ({ children, ...props }) => <td {...props}>{renderWithLineBreaks(children)}</td>,
  th: ({ children, ...props }) => <th {...props}>{renderWithLineBreaks(children)}</th>,
  p: ({ children, ...props }) => <p {...props}>{renderWithLineBreaks(children)}</p>,
  li: ({ children, ...props }) => <li {...props}>{renderWithLineBreaks(children)}</li>,
};

export const MarkdownRenderer = React.memo(function MarkdownRenderer({ content, className = '' }) {
  if (!content) return null;

  return (
    <div className={`markdown-body ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkMath, remarkGfm]}
        rehypePlugins={[rehypeKatex]}
        components={markdownComponents}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
});
