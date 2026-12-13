/**
 * Centralized API client with automatic proxy fallback to direct backend URL.
 */
const backendPort = import.meta.env.BACKEND_PORT || '8000';
const PRIMARY_BASE_URL = '/api';
const FALLBACK_BASE_URL = `http://127.0.0.1:${backendPort}/api`;

export async function apiClient(endpoint, options = {}) {
  const url = `${PRIMARY_BASE_URL}${endpoint}`;
  try {
    const res = await fetch(url, options);
    if (!res.ok && res.status >= 500) {
      // If server error via proxy, attempt fallback directly
      return await fallbackFetch(endpoint, options);
    }
    return res;
  } catch (err) {
    // If proxy failed completely (e.g. network disconnect or direct vite proxy error)
    if (options.signal?.aborted) throw err;
    return await fallbackFetch(endpoint, options);
  }
}

async function fallbackFetch(endpoint, options) {
  const fallbackUrl = `${FALLBACK_BASE_URL}${endpoint}`;
  return await fetch(fallbackUrl, options);
}
