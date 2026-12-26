import type { MessageResponse, TokenPair } from './backend-types';

/**
 * Thin fetch client for the HelpX FastAPI backend.
 *
 * - Base URL comes from VITE_API_BASE_URL (falls back to the local Docker default).
 * - Access + refresh tokens are kept in localStorage. Refresh tokens rotate, so a
 *   single-flight refresh guards concurrent 401s and persists the new pair.
 * - Errors are normalised into ApiError from the backend envelope
 *   `{ error: { code, message, details, request_id } }`.
 */

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/+$/, '');

const SESSION_KEY = 'helpx.session.v2';

export interface StoredSession {
  accessToken: string;
  refreshToken: string;
}

type SessionListener = (session: StoredSession | null) => void;
const listeners = new Set<SessionListener>();

export function onSessionChange(listener: SessionListener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emitSession(session: StoredSession | null) {
  for (const l of listeners) {
    try {
      l(session);
    } catch {
      /* ignore listener failures */
    }
  }
}

export function getStoredSession(): StoredSession | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredSession>;
    if (typeof parsed.accessToken === 'string' && typeof parsed.refreshToken === 'string' && parsed.accessToken) {
      return { accessToken: parsed.accessToken, refreshToken: parsed.refreshToken };
    }
  } catch {
    /* corrupt storage — fall through */
  }
  return null;
}

export function setStoredSession(session: StoredSession | null) {
  try {
    if (session) localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    else localStorage.removeItem(SESSION_KEY);
  } catch {
    /* storage unavailable (private mode) — session lives in memory only via listeners */
  }
  emitSession(session);
}

export function getAccessToken(): string | null {
  return getStoredSession()?.accessToken ?? null;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  requestId: string | null;

  constructor(status: number, code: string, message: string, details?: unknown, requestId?: string | null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details ?? null;
    this.requestId = requestId ?? null;
  }
}

/** Human-friendly one-line message for an unknown error. */
export function errorMessage(err: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (err instanceof ApiError) {
    // Validation errors: prefer the first field message.
    const fieldErr = firstFieldError(err.details);
    if (fieldErr) return fieldErr;
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

/** Extracts the first `{field, message}` entry from a 422 validation payload, if present. */
export function firstFieldError(details: unknown): string | null {
  if (!details || typeof details !== 'object') return null;
  const d = details as Record<string, unknown>;
  const errors = d.errors;
  if (Array.isArray(errors) && errors.length > 0) {
    const first = errors[0] as Record<string, unknown>;
    if (typeof first?.message === 'string' && first.message) {
      return typeof first.field === 'string' && first.field ? first.message : first.message;
    }
  }
  return null;
}

export function isApiError(err: unknown): err is ApiError {
  return err instanceof ApiError;
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  /** Set to false for login/register/refresh (no Authorization header, no auto-refresh). */
  auth?: boolean;
  query?: Record<string, string | number | boolean | null | undefined>;
  signal?: AbortSignal;
  /** Optional FormData/Blob body sent as-is. */
  rawBody?: BodyInit;
  headers?: Record<string, string>;
  /** Internal: prevents infinite retry loops. */
  _retried?: boolean;
}

function buildUrl(path: string, query?: RequestOptions['query']): string {
  let url = path.startsWith('http://') || path.startsWith('https://') ? path : API_BASE + (path.startsWith('/') ? path : '/' + path);
  if (query) {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v === undefined || v === null || v === '') continue;
      params.set(k, String(v));
    }
    const qs = params.toString();
    if (qs) url += (url.includes('?') ? '&' : '?') + qs;
  }
  return url;
}

async function parseError(res: Response): Promise<ApiError> {
  let code = `HTTP_${res.status}`;
  let message = res.statusText || 'Request failed';
  let details: unknown = null;
  let requestId: string | null = res.headers.get('x-request-id');
  const text = await res.text().catch(() => '');
  if (text) {
    try {
      const data = JSON.parse(text) as Record<string, unknown>;
      const env = (data.error ?? data) as Record<string, unknown>;
      if (typeof env.code === 'string') code = env.code;
      if (typeof env.message === 'string') message = env.message;
      if (env.details !== undefined) details = env.details;
      if (typeof env.request_id === 'string') requestId = env.request_id;
      // FastAPI default validation envelope: { detail: [...] }
      if (Array.isArray(data.detail)) {
        code = 'VALIDATION_ERROR';
        message = 'Please check the highlighted fields.';
        details = { errors: (data.detail as Record<string, unknown>[]).map((e) => ({ field: e.loc, message: e.msg, type: e.type })) };
      } else if (typeof data.detail === 'string') {
        message = data.detail;
      }
    } catch {
      /* non-JSON error body */
    }
  }
  return new ApiError(res.status, code, message, details, requestId);
}

// ── Refresh (single flight, rotating tokens) ────────────────────────────

let refreshPromise: Promise<StoredSession | null> | null = null;

async function rawRefresh(refreshToken: string): Promise<TokenPair> {
  const res = await fetch(buildUrl('/auth/refresh'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as TokenPair;
}

/**
 * Refreshes the access token using the stored refresh token. Concurrent callers share
 * one network request. Returns null when there is no valid refresh token.
 */
export function refreshSession(): Promise<StoredSession | null> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    const current = getStoredSession();
    if (!current?.refreshToken) return null;
    try {
      const pair = await rawRefresh(current.refreshToken);
      // Only overwrite if the stored refresh token is still the one we used (no other tab/logout swapped it).
      const latest = getStoredSession();
      if (!latest || latest.refreshToken !== current.refreshToken) return latest;
      const next = { accessToken: pair.access_token, refreshToken: pair.refresh_token };
      setStoredSession(next);
      return next;
    } catch (err) {
      // A rejected refresh token means the session is gone; network failures keep it so a retry can succeed.
      if (err instanceof ApiError && err.status >= 400 && err.status < 500) {
        setStoredSession(null);
      }
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

/** Saves a TokenPair returned by login/register into local storage. */
export function saveTokens(pair: TokenPair) {
  setStoredSession({ accessToken: pair.access_token, refreshToken: pair.refresh_token });
}

// ── Core request ────────────────────────────────────────────────────────

export async function apiFetch<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, auth = true, query, signal, rawBody, headers = {}, _retried } = opts;
  let url: string;
  try {
    url = buildUrl(path, query);
  } catch {
    throw new ApiError(0, 'BAD_URL', 'Invalid API base URL.');
  }

  const finalHeaders: Record<string, string> = { Accept: 'application/json', ...headers };
  let payload: BodyInit | undefined = rawBody;
  if (rawBody === undefined && body !== undefined) {
    finalHeaders['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  if (auth) {
    const token = getAccessToken();
    if (token) finalHeaders.Authorization = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(url, { method, headers: finalHeaders, body: payload, signal });
  } catch (err) {
    if ((err as Error)?.name === 'AbortError') throw err;
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the HelpX server. Check your connection and try again.');
  }

  // Transparent refresh + single retry on expired/revoked tokens.
  if (res.status === 401 && auth && !_retried) {
    let code = 'UNAUTHORIZED';
    try {
      const clone = res.clone();
      const data = (await clone.json()) as { error?: { code?: string } };
      if (data?.error?.code) code = data.error.code;
      // Wrong credentials on login/register-like endpoints should not try refreshing.
      if (['INVALID_CREDENTIALS', 'ACCOUNT_SUSPENDED', 'ACCOUNT_PENDING_DELETION'].includes(code)) {
        throw await parseError(res);
      }
    } catch (e) {
      if (e instanceof ApiError) throw e;
    }
    if (!getStoredSession()?.refreshToken) throw await parseError(res);
    const refreshed = await refreshSession();
    if (!refreshed) {
      setStoredSession(null);
      throw await parseError(res);
    }
    return apiFetch<T>(path, { ...opts, _retried: true });
  }

  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  if (!text) return undefined as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    return text as unknown as T;
  }
}

export const api = {
  get: <T>(path: string, query?: RequestOptions['query'], signal?: AbortSignal) => apiFetch<T>(path, { method: 'GET', query, signal }),
  post: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'POST', body: body ?? {} }),
  put: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'PUT', body: body ?? {} }),
  patch: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'PATCH', body: body ?? {} }),
  del: <T>(path: string) => apiFetch<T>(path, { method: 'DELETE' }),
};

// ── Auth helpers ────────────────────────────────────────────────────────

export async function loginRequest(email: string, password: string): Promise<TokenPair> {
  return apiFetch<TokenPair>('/auth/login', { method: 'POST', body: { email, password }, auth: false });
}

/** Calls POST /auth/logout with the current refresh token; never throws. */
export async function logoutRequest(): Promise<void> {
  const session = getStoredSession();
  if (!session) return;
  try {
    await apiFetch<MessageResponse>('/auth/logout', {
      method: 'POST',
      body: { refresh_token: session.refreshToken },
      auth: true,
      _retried: true,
    });
  } catch {
    /* best effort — local session is cleared regardless */
  }
}

// ── Signed upload helpers (pre-signed local/S3 URLs) ────────────────────

export interface UploadTicketLike {
  upload_url: string;
  method: string;
  headers: Record<string, string>;
}

/**
 * Uploads a file body to a pre-signed URL using exactly the headers the backend
 * signed. Throws an Error with a friendly message when the storage rejects it.
 */
export async function uploadToTicket(ticket: UploadTicketLike, file: File | Blob): Promise<void> {
  let res: Response;
  try {
    res = await fetch(ticket.upload_url, {
      method: ticket.method || 'PUT',
      headers: ticket.headers,
      body: file,
    });
  } catch {
    throw new ApiError(0, 'UPLOAD_FAILED', 'Upload failed — the storage service could not be reached.');
  }
  if (!res.ok) {
    throw new ApiError(res.status, 'UPLOAD_FAILED', `Upload failed (storage responded ${res.status}). Please try again.`);
  }
}

// ── Realtime: WebSocket presence/heartbeat only ─────────────────────────

/**
 * Connects to /api/v1/ws?token=… . The backend only authenticates the socket and
 * answers ping frames with pong; it does NOT push updates. Fresh data arrives by
 * polling REST endpoints. Reconnects automatically; returns a stop function.
 */
export function startHeartbeat(opts: {
  getToken: () => string | null;
  onStatus?: (connected: boolean) => void;
}): () => void {
  let stopped = false;
  let socket: WebSocket | null = null;
  let pingTimer: ReturnType<typeof setInterval> | null = null;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let attempts = 0;

  const cleanupSocket = () => {
    if (pingTimer) clearInterval(pingTimer);
    pingTimer = null;
    if (socket) {
      socket.onopen = null;
      socket.onclose = null;
      socket.onerror = null;
      socket.onmessage = null;
      try {
        socket.close();
      } catch {
        /* already closed */
      }
      socket = null;
    }
  };

  const scheduleReconnect = () => {
    if (stopped || reconnectTimer) return;
    const delay = Math.min(30000, 2000 * 2 ** Math.min(attempts, 4));
    attempts += 1;
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      connect();
    }, delay);
  };

  const connect = () => {
    if (stopped) return;
    const token = opts.getToken();
    if (!token) return;
    const wsBase = API_BASE.startsWith('/')
      ? `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}${API_BASE}`
      : API_BASE.replace(/^http/i, 'ws');
    let ws: WebSocket;
    try {
      ws = new WebSocket(`${wsBase}/ws?token=${encodeURIComponent(token)}`);
    } catch {
      scheduleReconnect();
      return;
    }
    socket = ws;
    ws.onopen = () => {
      attempts = 0;
      opts.onStatus?.(true);
      try {
        ws.send(JSON.stringify({ type: 'ping' }));
      } catch {
        /* ignore */
      }
      pingTimer = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          try {
            ws.send(JSON.stringify({ type: 'ping' }));
          } catch {
            /* ignore */
          }
        }
      }, 25000);
    };
    ws.onmessage = () => {
      /* pong / hello — nothing to do; REST polling drives UI updates */
    };
    ws.onerror = () => {
      /* onclose follows */
    };
    ws.onclose = () => {
      opts.onStatus?.(false);
      cleanupSocket();
      if (!stopped) scheduleReconnect();
    };
  };

  connect();
  return () => {
    stopped = true;
    if (reconnectTimer) clearTimeout(reconnectTimer);
    reconnectTimer = null;
    cleanupSocket();
    opts.onStatus?.(false);
  };
}
