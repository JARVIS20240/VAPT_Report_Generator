/**
 * Axios instance + JWT refresh interceptor.
 */
import axios, {
  AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from "axios";

let accessToken: string | null = typeof localStorage !== "undefined" ? localStorage.getItem("access_token") : null;
let refreshToken: string | null = typeof localStorage !== "undefined" ? localStorage.getItem("refresh_token") : null;
let onUnauthorized: (() => void) | null = null;

export function setTokens(access: string | null, refresh: string | null) {
  accessToken = access;
  refreshToken = refresh;
  if (typeof localStorage !== "undefined") {
    if (access) {
      localStorage.setItem("access_token", access);
    } else {
      localStorage.removeItem("access_token");
    }
    if (refresh) {
      localStorage.setItem("refresh_token", refresh);
    } else {
      localStorage.removeItem("refresh_token");
    }
  }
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

let isRefreshing = false;
let failedQueue: Array<{
  resolve: (token: string) => void;
  reject: (err: any) => void;
}> = [];

const processQueue = (error: any, token: string | null = null) => {
  failedQueue.forEach((prom) => {
    if (error) {
      prom.reject(error);
    } else {
      prom.resolve(token as string);
    }
  });
  failedQueue = [];
};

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
      if (isRefreshing) {
        return new Promise(function (resolve, reject) {
          failedQueue.push({ resolve, reject });
        })
          .then((token) => {
            original._retried = true;
            original.headers = { ...(original.headers ?? {}) };
            (original.headers as Record<string, string>).Authorization = `Bearer ${token}`;
            return api.request(original);
          })
          .catch((err) => {
            return Promise.reject(err);
          });
      }

      original._retried = true;
      isRefreshing = true;

      return new Promise(function (resolve, reject) {
        axios
          .post<{ access: string; refresh?: string }>(
            "/api/auth/refresh",
            { refresh: refreshToken },
            { headers: { "Content-Type": "application/json" } },
          )
          .then(({ data }) => {
            setTokens(data.access, data.refresh ?? refreshToken);
            processQueue(null, data.access);
            original.headers = { ...(original.headers ?? {}) };
            (original.headers as Record<string, string>).Authorization = `Bearer ${data.access}`;
            resolve(api.request(original));
          })
          .catch((err) => {
            processQueue(err, null);
            reject(err);
          })
          .finally(() => {
            isRefreshing = false;
          });
      });
    }

    if (error.response?.status === 401) {
      setTokens(null, null);
      onUnauthorized?.();
    }

    return Promise.reject(error);
  },
);
