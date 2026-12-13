/**
 * Utility to parse thinking tags (<think>...</think>, <thought>...</thought>, etc.)
 * from streaming or raw LLM output.
 */
export function parseMessage(text) {
  if (!text) return { thinking: null, content: '', isThinkingFinished: true };

  const normalized = text
    .split('<thought>').join('<think>')
    .split('</thought>').join('</think>')
    .split('[Begin thinking]').join('<think>')
    .split('[End thinking]').join('</think>');

  const thinkParts = [];
  const contentParts = [];
  let isThinkingFinished = true;

  let remaining = normalized;
  while (remaining.length > 0) {
    const thinkStart = remaining.indexOf('<think>');
    if (thinkStart === -1) {
      contentParts.push(remaining);
      break;
    }

    if (thinkStart > 0) {
      contentParts.push(remaining.substring(0, thinkStart));
    }

    const afterStart = remaining.substring(thinkStart + 7);
    const thinkEnd = afterStart.indexOf('</think>');
    if (thinkEnd !== -1) {
      thinkParts.push(afterStart.substring(0, thinkEnd));
      remaining = afterStart.substring(thinkEnd + 8);
    } else {
      thinkParts.push(afterStart);
      isThinkingFinished = false;
      remaining = '';
    }
  }

  const thinking = thinkParts.length > 0 
    ? thinkParts.join('\n\n').split('<think>').join('').split('</think>').join('').trim() 
    : null;
  const content = contentParts.join('').trimStart();

  return { thinking, content, isThinkingFinished };
}
