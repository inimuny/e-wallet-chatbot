import { apiClient } from './client';

export async function fetchInitStream(signal) {
  const response = await apiClient('/init-stream', { signal });
  if (!response.ok) {
    throw new Error(`Init stream HTTP ${response.status}`);
  }
  return response;
}

export async function fetchQueryStream({ query, image, sessionId }, signal) {
  const response = await apiClient('/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      query: query || 'Analyze this image and provide relevant information.',
      image: image ?? null,
      session_id: sessionId,
    }),
    signal,
  });

  if (!response.ok) {
    let errDetail = `HTTP ${response.status}`;
    try {
      const errJson = await response.json();
      if (errJson.detail) errDetail = errJson.detail;
    } catch {
      // Ignore
    }
    throw new Error(errDetail);
  }

  return response;
}
