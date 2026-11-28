/**
 * The axios client, and the access-token policy.
 *
 * The access token lives in this module's closure — in JavaScript memory,
 * never in localStorage, because anything in localStorage is readable by any
 * injected script. The refresh token is in an HttpOnly cookie this code cannot
 * read at all; `withCredentials` is what lets the browser send it.
 *
 * The consequence to be aware of: a page reload loses the access token, so the
 * app calls /auth/refresh/ once on startup to restore the session from the
 * cookie. That is the trade-off this design accepts in exchange for not
 * storing a bearer token where XSS can reach it.
 */
import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios';
import type { ApiErrorBody } from './types';

const baseURL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1';

/**
 * The origin the API is served from, for links that leave the SPA — Swagger UI
 * and the Django admin.
 *
 * In production VITE_API_BASE_URL is the relative "/api/v1", so this resolves
 * to the page's own origin and the links follow the deployment. In dev the
 * variable is absolute (localhost:8000) and they point at the API port.
 * Hard-coding localhost here, as these links once did, breaks every one of
 * them the moment the app is deployed anywhere.
 */
export const apiOrigin: string = (() => {
  try {
    return new URL(baseURL, window.location.origin).origin;
  } catch {
    return window.location.origin;
  }
})();

let accessToken: string | null = null;
let onAuthLost: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function registerAuthLostHandler(handler: () => void): void {
  onAuthLost = handler;
}

export const api = axios.create({
  baseURL,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
});

const WRITE_METHODS = new Set(['post', 'put', 'patch', 'delete']);

api.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  // Every write carries an Idempotency-Key. The web app does not strictly need
  // it, but the server-side replay it exercises is what makes Part 2's offline
  // sync safe, and it costs one header here.
  const method = (config.method ?? 'get').toLowerCase();
  if (WRITE_METHODS.has(method) && !config.headers['Idempotency-Key']) {
    config.headers['Idempotency-Key'] = crypto.randomUUID();
  }
  return config;
});

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean };

let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  // One refresh at a time: several 401s arriving together must not fire
  // several rotations, which would blacklist each other's tokens.
  if (!refreshInFlight) {
    refreshInFlight = axios
      .post<{ access: string }>(`${baseURL}/auth/refresh/`, {}, { withCredentials: true })
      .then((response) => response.data.access)
      .catch(() => null)
      .finally(() => {
        refreshInFlight = null;
      });
  }
  const token = await refreshInFlight;
  setAccessToken(token);
  return token;
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiErrorBody>) => {
    const config = error.config as RetriableConfig | undefined;
    const isAuthCall = config?.url?.includes('/auth/');

    if (error.response?.status === 401 && config && !config._retried && !isAuthCall) {
      config._retried = true;
      const token = await refreshAccessToken();
      if (token) {
        return api(config);
      }
      onAuthLost?.();
    }
    return Promise.reject(error);
  },
);

export { refreshAccessToken };

/** Normalised error, so forms bind field messages without per-form code. */
export interface ParsedApiError {
  detail: string;
  code: string;
  fields: Record<string, string[]>;
  status?: number;
}

export function parseApiError(error: unknown): ParsedApiError {
  if (axios.isAxiosError<ApiErrorBody>(error)) {
    const body = error.response?.data;
    if (body && typeof body === 'object' && 'detail' in body) {
      return {
        detail: body.detail,
        code: body.code ?? 'error',
        fields: body.fields ?? {},
        status: error.response?.status,
      };
    }
    return {
      detail: error.message || 'Network error.',
      code: 'network_error',
      fields: {},
      status: error.response?.status,
    };
  }
  return { detail: 'Something went wrong.', code: 'unknown', fields: {} };
}

export function fieldError(error: ParsedApiError | null, field: string): string | undefined {
  return error?.fields?.[field]?.join(' ');
}
