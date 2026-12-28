import type { ApiErrorEnvelope, HealthResponse } from "@/types/api";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

let inMemoryAccessToken: string | null = null;
let inFlightRefresh: Promise<boolean> | null = null;

export const SESSION_EXPIRED_EVENT = "ac:session-expired";

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

function readCookie(name: string): string | null {
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, message: string, code = "API_ERROR") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function sendRefreshRequest(): Promise<Response> {
  const csrf = readCookie("ac_csrf_token");
  return fetch(`${API_BASE_URL}/auth/refresh`, {
    method: "POST",
    credentials: "include",
    headers: {
      Accept: "application/json",
      "X-CSRF-Token": csrf ?? "",
    },
  });
}

export async function postRefresh(): Promise<Response> {
  const execute = async (): Promise<Response> => {
    let res = await sendRefreshRequest();
    if (res.status === 409) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      res = await sendRefreshRequest();
    }
    return res;
  };
  if (typeof navigator !== "undefined" && navigator.locks?.request) {
    return navigator.locks.request("ac-refresh", execute);
  }
  return execute();
}

async function performSingleFlightRefresh(): Promise<boolean> {
  if (inFlightRefresh) {
    return inFlightRefresh;
  }
  const csrf = readCookie("ac_csrf_token");
  if (!csrf) {
    return false;
  }

  inFlightRefresh = postRefresh()
    .then(async (resp) => {
      if (!resp.ok) {
        setAccessToken(null);
        window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
        return false;
      }
      const data = (await resp.json()) as { access_token?: string };
      if (!data.access_token) {
        setAccessToken(null);
        window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
        return false;
      }
      setAccessToken(data.access_token);
      return true;
    })
    .catch(() => {
      setAccessToken(null);
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
      return false;
    })
    .finally(() => {
      inFlightRefresh = null;
    });

  return inFlightRefresh;
}

interface RequestOptions extends RequestInit {
  includeCsrf?: boolean;
  auth?: boolean;
  _retried?: boolean;
}

const NO_REFRESH_PATHS = new Set(["/auth/login", "/auth/refresh", "/auth/logout", "/auth/register"]);

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { includeCsrf = false, auth = false, _retried = false, headers, ...rest } = options;
  const mergedHeaders = new Headers(headers);
  mergedHeaders.set("Accept", "application/json");

  if (rest.body && !mergedHeaders.has("Content-Type")) {
    mergedHeaders.set("Content-Type", "application/json");
  }

  if (auth && inMemoryAccessToken) {
    mergedHeaders.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }

  if (includeCsrf) {
    const csrf = readCookie("ac_csrf_token");
    if (csrf) {
      mergedHeaders.set("X-CSRF-Token", csrf);
    }
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers: mergedHeaders,
    credentials: "include",
  });

  // Single-flight transparent refresh on expired access JWT (strictly max 1 retry, no loops).
  if (
    response.status === 401 &&
    auth &&
    !_retried &&
    !NO_REFRESH_PATHS.has(path)
  ) {
    const refreshed = await performSingleFlightRefresh();
    if (refreshed) {
      return apiRequest<T>(path, { ...options, _retried: true });
    }
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code = `HTTP_${response.status}`;
    try {
      const payload = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (payload.error?.message) {
        message = payload.error.message;
        code = payload.error.code ?? code;
      }
    } catch {
      // Ignore non-JSON error bodies.
    }
    throw new ApiError(response.status, message, code);
  }

  return response.json() as Promise<T>;
}

export function fetchApiHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health");
}
