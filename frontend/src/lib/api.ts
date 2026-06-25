/**
 * Axios instance + JWT refresh interceptor.
 *
 * Tokens live in module-scoped variables (memory only). They survive client-side
 * route changes but are cleared on full page reload — by design, so we don't
 * leak tokens to localStorage / XSS or fight with httpOnly-cookie CSRF setup.
 */
import axios, {
  AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from "axios";

let accessToken: string | null = null;
let refreshToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setTokens(access: string | null, refresh: string | null) {
  accessToken = access;
  refreshToken = refresh;
}

export function getAccessToken() {
  return accessToken;
}

export function setOnUnauthorized(handler: (() => void) | null) {
  onUnauthorized = handler;
}

export const api = axios.create({
  baseURL: "/api",
  headers: { "Content-Type": "application/json" },
});

// Attach the access token to every outgoing request.
api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

// Single in-flight refresh promise so concurrent 401s don't trigger N refreshes.
let refreshInFlight: Promise<string> | null = null;

async function refreshAccessToken(): Promise<string> {
  if (!refreshToken) throw new Error("no refresh token");
  if (refreshInFlight) return refreshInFlight;

  refreshInFlight = axios
    .post<{ access: string; refresh?: string }>(
      "/api/auth/refresh",
      { refresh: refreshToken },
      { headers: { "Content-Type": "application/json" } },
    )
    .then((res) => {
      accessToken = res.data.access;
      if (res.data.refresh) refreshToken = res.data.refresh;
      return res.data.access;
    })
    .finally(() => {
      refreshInFlight = null;
    });

  return refreshInFlight;
}

api.interceptors.response.use(
  (res) => res,
  async (error: AxiosError) => {
    const original = error.config as
      | (AxiosRequestConfig & { _retried?: boolean })
      | undefined;

    if (
      error.response?.status === 401 &&
      original &&
      !original._retried &&
      refreshToken &&
      !original.url?.includes("/auth/refresh")
    ) {
      original._retried = true;
      try {
        const fresh = await refreshAccessToken();
        original.headers = { ...(original.headers ?? {}) };
        (original.headers as Record<string, string>).Authorization = `Bearer ${fresh}`;
        return api.request(original);
      } catch {
        // Refresh failed — fall through to logout.
      }
    }

    if (error.response?.status === 401) {
      setTokens(null, null);
      onUnauthorized?.();
    }

    return Promise.reject(error);
  },
);
