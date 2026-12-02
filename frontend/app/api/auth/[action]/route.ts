import { NextRequest, NextResponse } from "next/server";

const COOKIE_ACCESS = "dreams_access";
const COOKIE_REFRESH = "dreams_refresh";
const AUTH_ENDPOINTS: Record<string, string> = {
  signin: "/auth/login",
  signup: "/auth/register",
  "request-otp": "/auth/otp/request",
  "verify-otp": "/auth/otp/verify",
  refresh: "/auth/refresh",
};

function apiBase() {
  return (process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8013/api/v1").replace(/\/$/, "");
}

function secureCookiesForRequest(request: NextRequest): boolean {
  if (request.nextUrl.protocol === "https:") return true;
  const hostname = request.nextUrl.hostname.replace(/^\[|\]$/g, "");
  const isLoopback = ["localhost", "127.0.0.1", "::1"].includes(hostname);
  return !isLoopback && (process.env.APP_ENV === "production" || process.env.NODE_ENV === "production");
}

function firstHeaderValue(value: string | null): string | undefined {
  return value?.split(",", 1)[0]?.trim() || undefined;
}

function readableErrorDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return fallback;
  const messages = detail.flatMap((issue) => {
    if (!issue || typeof issue !== "object") return [];
    const message = "msg" in issue && typeof issue.msg === "string" ? issue.msg : "";
    if (!message) return [];
    const location = "loc" in issue && Array.isArray(issue.loc)
      ? issue.loc.filter((part) => part !== "body").map(String).join(".")
      : "";
    return [location ? `${location}: ${message}` : message];
  });
  return messages.join("; ") || fallback;
}

function isSameOriginRequest(request: NextRequest): boolean {
  if (request.headers.get("sec-fetch-site") === "cross-site") return false;

  const originHeader = request.headers.get("origin");
  const refererHeader = request.headers.get("referer");
  const source = originHeader || refererHeader;
  const requestHost = firstHeaderValue(request.headers.get("x-forwarded-host"))
    || request.headers.get("host")
    || request.nextUrl.host;
  const forwardedProto = firstHeaderValue(request.headers.get("x-forwarded-proto"));
  const protocol = forwardedProto ? `${forwardedProto.replace(/:$/, "")}:` : request.nextUrl.protocol;

  if (!source) {
    // Some same-origin browser requests omit Origin. Fetch Metadata still lets
    // us accept those while rejecting requests explicitly marked cross-site.
    return request.headers.get("sec-fetch-site") === "same-origin";
  }

  try {
    const sourceUrl = new URL(source);
    const expectedUrl = new URL(`${protocol}//${requestHost}`);
    const isLoopback = ["localhost", "127.0.0.1", "::1"].includes(expectedUrl.hostname.replace(/^\[|\]$/g, ""));
    const production = process.env.APP_ENV === "production"
      || (!process.env.APP_ENV && process.env.NODE_ENV === "production");
    return sourceUrl.origin === expectedUrl.origin && (!production || isLoopback || protocol === "https:");
  } catch {
    return false;
  }
}

function readExpiry(token: string, fallbackSeconds: number) {
  try {
    const payload = JSON.parse(Buffer.from(token.split(".")[1], "base64url").toString("utf8"));
    const seconds = Number(payload.exp) - Math.floor(Date.now() / 1000);
    return Number.isFinite(seconds) && seconds > 0 ? seconds : fallbackSeconds;
  } catch {
    return fallbackSeconds;
  }
}

export async function POST(request: NextRequest, context: { params: Promise<{ action: string }> }) {
  const { action } = await context.params;
  if (!isSameOriginRequest(request)) {
    return NextResponse.json({ detail: "A same-origin request is required." }, { status: 403 });
  }
  if (action === "logout") {
    const response = NextResponse.json({ ok: true });
    const refresh = request.cookies.get(COOKIE_REFRESH)?.value;
    if (refresh) {
      try {
        await fetch(`${apiBase()}/auth/logout`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Request-ID": request.headers.get("x-request-id") || crypto.randomUUID() },
          body: JSON.stringify({ refresh_token: refresh }),
          cache: "no-store",
        });
      } catch { /* Local cookie removal still completes when the API is unavailable. */ }
    }
    const secure = secureCookiesForRequest(request);
    response.cookies.set(COOKIE_ACCESS, "", { httpOnly: true, sameSite: "strict", secure, path: "/", maxAge: 0 });
    response.cookies.set(COOKIE_REFRESH, "", { httpOnly: true, sameSite: "strict", secure, path: "/", maxAge: 0 });
    return response;
  }

  const backendPath = AUTH_ENDPOINTS[action];
  if (!backendPath) return NextResponse.json({ detail: "Unknown authentication action." }, { status: 404 });

  let body: Record<string, unknown>;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "A valid JSON request body is required." }, { status: 400 });
  }
  if (action === "refresh") {
    const refresh = request.cookies.get(COOKIE_REFRESH)?.value;
    if (!refresh) return NextResponse.json({ detail: "Session expired. Sign in again." }, { status: 401 });
    body = { refresh_token: refresh };
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${apiBase()}${backendPath}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json", "X-Request-ID": request.headers.get("x-request-id") || crypto.randomUUID() },
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ detail: "Authentication service is unavailable." }, { status: 503 });
  }

  let payload: Record<string, unknown> = {};
  try {
    payload = await upstream.json();
  } catch {
    payload = { detail: "Authentication service returned an invalid response." };
  }
  if (!upstream.ok) {
    const detail = readableErrorDetail(payload.detail, "Authentication request failed.");
    return NextResponse.json({ detail }, { status: upstream.status });
  }

  const accessToken = typeof payload.access_token === "string" ? payload.access_token : "";
  const refreshToken = typeof payload.refresh_token === "string" ? payload.refresh_token : "";
  delete payload.access_token;
  delete payload.refresh_token;
  const response = NextResponse.json(payload, { status: upstream.status });
  const secure = secureCookiesForRequest(request);
  if (accessToken) {
    response.cookies.set(COOKIE_ACCESS, accessToken, {
      httpOnly: true,
      secure,
      sameSite: "strict",
      path: "/",
      maxAge: readExpiry(accessToken, 15 * 60),
    });
  }
  if (refreshToken) {
    response.cookies.set(COOKIE_REFRESH, refreshToken, {
      httpOnly: true,
      secure,
      sameSite: "strict",
      path: "/",
      maxAge: readExpiry(refreshToken, 7 * 24 * 60 * 60),
    });
  }
  return response;
}
