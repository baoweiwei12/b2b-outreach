/**
 * Typed client for the workbench API (types generated from openapi.json by `pnpm gen:api`).
 *
 * The server only accepts writes that carry `X-Workbench: 1` and a JSON body, so the middleware
 * adds both to every non-GET request. Any non-2xx response is thrown as an ApiError carrying the
 * server's message, which is written for a person to read (in Chinese).
 */
import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./schema";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const SAFE_METHODS = new Set(["GET", "HEAD"]);

const workbench: Middleware = {
  onRequest({ request }) {
    if (SAFE_METHODS.has(request.method)) return undefined;
    // Writes must have a JSON body, `{}` when there is nothing to send.
    const req = request.body === null ? new Request(request, { body: "{}" }) : request;
    req.headers.set("X-Workbench", "1");
    req.headers.set("Content-Type", "application/json");
    return req;
  },
  async onResponse({ response }) {
    if (response.ok) return undefined;
    let message = response.statusText || `HTTP ${response.status}`;
    try {
      const body: unknown = await response.clone().json();
      if (body && typeof body === "object" && "error" in body && typeof body.error === "string") message = body.error;
    } catch {
      // not JSON: keep the status text
    }
    throw new ApiError(response.status, message);
  },
};

export const api = createClient<paths>({ baseUrl: "" });
api.use(workbench);

/** The response data of a successful call (errors were already thrown by the middleware). */
export async function call<D>(request: Promise<{ data?: D; response: Response }>): Promise<D> {
  const { data, response } = await request;
  if (data === undefined) throw new ApiError(response.status, "服务器没有返回内容");
  return data;
}

/** A message for a toast or banner. */
export function errMsg(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  if (e instanceof TypeError) return "连不上工作台服务";
  return e instanceof Error ? e.message : String(e);
}

export const isConflict = (e: unknown): boolean => e instanceof ApiError && e.status === 409;
