export const DEFAULT_API_BASE_URL = 'http://localhost:8000/api';

function trimTrailingSlash(value: string): string {
  return value.replace(/\/+$/, '');
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (typeof configured === 'string' && configured.trim().length > 0) {
    return trimTrailingSlash(configured.trim());
  }
  return DEFAULT_API_BASE_URL;
}

export function getWsBaseUrl(): string {
  const explicitWs = import.meta.env.VITE_WS_BASE_URL;
  if (typeof explicitWs === 'string' && explicitWs.trim().length > 0) {
    return trimTrailingSlash(explicitWs.trim());
  }

  const apiBase = getApiBaseUrl();
  try {
    const parsed = new URL(apiBase);
    const protocol = parsed.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${protocol}//${parsed.host}/ws`;
  } catch {
    return 'ws://localhost:8000/ws';
  }
}

export function getBackendOrigin(): string {
  const apiBase = getApiBaseUrl();
  try {
    return new URL(apiBase).origin;
  } catch {
    return 'http://localhost:8000';
  }
}

/**
 * Resolves a backend-served media URL (e.g. annotated_video_url) against the configured backend origin.
 */
export function resolveBackendMediaUrl(url: string | null | undefined): string | null {
  if (!url) {
    return null;
  }
  if (/^https?:\/\//i.test(url)) {
    return url;
  }
  const origin = getBackendOrigin();
  return url.startsWith('/') ? `${origin}${url}` : `${origin}/${url}`;
}
