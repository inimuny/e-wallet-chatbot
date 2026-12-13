/**
 * Reusable helper to read and parse Server-Sent Events (SSE) from a fetch response stream.
 *
 * @param {Response} response - The fetch response containing a readable stream.
 * @param {Function} onEvent - Callback invoked for each SSE message: ({ event: string, data: any }) => void
 * @param {AbortSignal} [signal] - Optional abort signal for early cancellation.
 */
export async function readSSEStream(response, onEvent, signal) {
  if (!response.body) {
    throw new Error('Response body is empty or not readable');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let currentEvent = 'message';

  try {
    while (true) {
      if (signal?.aborted) {
        await reader.cancel();
        break;
      }

      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() ?? ''; // Retain last incomplete line in buffer

      for (const rawLine of lines) {
        const line = rawLine.replace(/\r$/, '');
        if (line.startsWith('event: ')) {
          currentEvent = line.substring(7).trim();
        } else if (line.startsWith('data: ')) {
          const dataStr = line.substring(6);
          if (dataStr === '[DONE]') continue;

          try {
            const data = JSON.parse(dataStr);
            onEvent({ event: currentEvent, data });
          } catch (parseErr) {
            console.error('Failed to parse SSE JSON data:', parseErr, dataStr);
          }
        } else if (line.trim() === '') {
          // Reset default event type between SSE blocks
          currentEvent = 'message';
        }
      }
    }
  } finally {
    try {
      reader.releaseLock();
    } catch {
      // Ignore if lock was already released
    }
  }
}
