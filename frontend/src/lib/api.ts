// Typed fetch layer over the Django backend. Base is the relative "/api" prefix so the
// same code works in dev (Vite proxies /api → :8001) and behind a single origin in prod.
const BASE = "/api";

// Fields are declared, not constructor parameter properties: tsconfig sets
// erasableSyntaxOnly, which rejects `constructor(readonly status: number)`.
export class ApiError extends Error {
  status: number;
  body: unknown;
  requestId?: string;

  constructor(status: number, body: unknown, requestId?: string) {
    super(`request failed with ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
    this.requestId = requestId;
  }
}

type JsonBody = unknown;

async function csrfToken(): Promise<string> {
  const res = await fetch(`${BASE}/auth/csrf`, { credentials: "same-origin" });
  if (!res.ok) throw new Error("Could not start a secure session");
  return ((await res.json()) as { csrfToken: string }).csrfToken;
}

async function request<T>(method: string, path: string, body?: JsonBody): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET" && method !== "HEAD") headers["X-CSRFToken"] = await csrfToken();
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });

  // FastAPI reports request-validation failures as 422 with a {detail: [...]} body.
  if (!res.ok) {
    const errBody = await res.json().catch(() => null);
    if (res.status === 422) highlightInvalidFields(errBody);
    throw new ApiError(res.status, errBody, res.headers.get("X-Request-ID") ?? undefined);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

// The response type is yours to declare: nothing infers across the Python boundary, so a
// TS interface here mirrors the endpoint's Pydantic model by hand — keep the two in sync.
export const apiGet = <T>(path: string) => request<T>("GET", path);
export const apiPost = <T>(path: string, body?: JsonBody) => request<T>("POST", path, body);
export const apiPut = <T>(path: string, body?: JsonBody) => request<T>("PUT", path, body);
export const apiPatch = <T>(path: string, body?: JsonBody) =>
  request<T>("PATCH", path, body);
export const apiDelete = <T>(path: string) => request<T>("DELETE", path);

async function authHeaders(): Promise<Record<string, string>> {
  return { "X-CSRFToken": await csrfToken() };
}

// multipart upload (no Content-Type: the browser adds the boundary)
export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { method: "POST", headers: await authHeaders(), body: form, credentials: "same-origin" });
  if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => null), res.headers.get("X-Request-ID") ?? undefined);
  return (await res.json()) as T;
}

// binary download through the backend (e.g. private dog photos)
export async function apiBlob(path: string): Promise<Blob> {
  const res = await fetch(`${BASE}${path}`, { credentials: "same-origin" });
  if (!res.ok) throw new ApiError(res.status, null, res.headers.get("X-Request-ID") ?? undefined);
  return res.blob();
}

// Friendly message from an ApiError body ({detail: string | [{msg}]})
type FieldError = { loc?: (string | number)[]; msg?: string; type?: string };

const fieldName = (e: FieldError) => String((e.loc ?? []).filter((x) => typeof x === "string" && x !== "body").pop() ?? "");
const human = (f: string) => (f ? f.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()) : "");

function friendly(e: FieldError): string {
  const t = e.type ?? "";
  if (t === "string_pattern_mismatch") return "contains characters that aren't allowed";
  if (t === "string_too_long") return "is too long";
  if (t === "string_too_short" || t === "missing") return "is required";
  if (t.startsWith("greater_than") || t.startsWith("less_than")) return String(e.msg ?? "is out of range").replace(/^Input should be/, "should be");
  return String(e.msg ?? "isn't valid").replace(/^Value error, /, "");
}

// Short names some forms use for a field (data-testid / id fragments).
const ALIASES: Record<string, string[]> = { distance_km: ["km"], duration_hours: ["hours"], price_gbp: ["price"], start_at: ["start"] };
let lastForm: HTMLFormElement | null = null;
if (typeof document !== "undefined") {
  document.addEventListener("submit", (e) => { lastForm = e.target as HTMLFormElement; }, true);
}

/** Mark the inputs a 422 response complains about (red outline, scroll + focus the first). */
function highlightInvalidFields(body: unknown) {
  const d = (body as { detail?: unknown } | null)?.detail;
  if (!Array.isArray(d) || typeof document === "undefined") return;
  const root: ParentNode = (lastForm && document.contains(lastForm) ? lastForm : document.activeElement?.closest("form")) ?? document;
  const hits: HTMLElement[] = [];
  for (const e of d as FieldError[]) {
    const f = fieldName(e);
    if (!f) continue;
    const keys = [f, f.replace(/_/g, "-"), ...(ALIASES[f] ?? [])];
    const els = Array.from(root.querySelectorAll<HTMLElement>("input, textarea, select, button[role='combobox']"));
    const el = els.find((x) => keys.some((k) => x.getAttribute("name") === k || (x.dataset.testid ?? "").includes(`-${k}`) || x.id.endsWith(`-${k}`)));
    if (el) hits.push(el);
  }
  hits.forEach((el) => {
    el.setAttribute("aria-invalid", "true");
    const clear = () => { el.removeAttribute("aria-invalid"); el.removeEventListener("input", clear); el.removeEventListener("change", clear); };
    el.addEventListener("input", clear);
    el.addEventListener("change", clear);
  });
  if (hits[0]) {
    hits[0].scrollIntoView({ behavior: "smooth", block: "center" });
    hits[0].focus({ preventScroll: true });
  }
}

export function errorMessage(err: unknown, fallback = "Something went wrong. Please try again."): string {
  if (err instanceof ApiError) {
    const body = err.body as { detail?: unknown } | null;
    const d = body?.detail;
    const reference = err.requestId ? ` (reference ${err.requestId})` : "";
    if (typeof d === "string") return `${d}${reference}`;
    if (Array.isArray(d) && d[0] && typeof d[0] === "object") {
      const e = d[0] as FieldError;
      const f = human(fieldName(e));
      return `${f ? `${f} ${friendly(e)} — check the highlighted field` : friendly(e)}${reference}`;
    }
    return `${fallback}${reference}`;
  }
  return fallback;
}
