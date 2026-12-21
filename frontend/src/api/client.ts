import { apiEndpoints } from "./endpoints";

interface CsrfBootstrapResponse {
  csrfToken: string;
}

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: BodyInit | null;
  json?: unknown;
}

export class ApiError extends Error {
  readonly status: number;
  readonly payload: unknown;

  constructor(status: number, message: string, payload?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

let csrfToken: string | null = null;
let csrfRequest: Promise<string> | null = null;

function errorMessage(payload: unknown, status: number): string {
  if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;
    for (const key of ["detail", "message"]) {
      const value = record[key];
      if (typeof value === "string" && value.trim()) return value;
    }
    const messages: string[] = [];
    for (const [field, value] of Object.entries(record)) {
      if (Array.isArray(value)) {
        for (const item of value) if (typeof item === "string") messages.push(`${field}: ${item}`);
      } else if (typeof value === "string") {
        messages.push(`${field}: ${value}`);
      }
    }
    if (messages.length) return messages.slice(0, 3).join(" · ");
  }
  return `The API returned HTTP ${status}.`;
}

async function fetchCsrfToken(): Promise<string> {
  if (csrfToken) return csrfToken;
  if (csrfRequest) return csrfRequest;

  csrfRequest = (async () => {
    let response: Response;
    try {
      response = await fetch(apiEndpoints.csrfBootstrap, {
        method: "GET",
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
    } catch {
      throw new ApiError(0, "The CSRF bootstrap endpoint could not be reached.");
    }

    const payload: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      throw new ApiError(response.status, errorMessage(payload, response.status), payload);
    }

    const token = (payload as CsrfBootstrapResponse | null)?.csrfToken;
    if (!token || typeof token !== "string") {
      throw new ApiError(response.status, "The server did not return a CSRF token.", payload);
    }
    csrfToken = token;
    return token;
  })();

  try {
    return await csrfRequest;
  } finally {
    csrfRequest = null;
  }
}

/** Clear the in-memory token after login/logout because Django rotates CSRF state. */
export function resetCsrfToken(): void {
  csrfToken = null;
  csrfRequest = null;
}

/** Same-origin JSON client using Django session cookies and CSRF on unsafe methods. */
export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");

  let body = options.body;
  if (options.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.json);
  }

  if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
    headers.set("X-CSRFToken", await fetchCsrfToken());
  }

  const { json: jsonBody, ...requestOptions } = options;
  void jsonBody;
  let response: Response;
  try {
    response = await fetch(path, {
      ...requestOptions,
      method,
      headers,
      body,
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "The Django API could not be reached.");
  }

  if (response.status === 204) return undefined as T;

  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, errorMessage(payload, response.status), payload);
  }
  return payload as T;
}
