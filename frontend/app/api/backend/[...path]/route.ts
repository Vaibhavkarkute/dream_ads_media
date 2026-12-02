import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

function apiBase() {
  return (process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8013/api/v1").replace(/\/$/, "");
}

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const segments = (await context.params).path || [];
  if (!segments.length || segments.some((part) => !part || part === "." || part === ".." || part.includes("\\"))) {
    return NextResponse.json({ detail: "Invalid API path." }, { status: 400 });
  }
  const target = `${apiBase()}/${segments.map((part) => encodeURIComponent(part)).join("/")}${request.nextUrl.search}`;
  const headers = new Headers();
  for (const name of ["accept", "content-type", "x-request-id"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const accessToken = request.cookies.get("dreams_access")?.value;
  if (accessToken) headers.set("authorization", `Bearer ${accessToken}`);

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: ["GET", "HEAD"].includes(request.method) ? undefined : await request.arrayBuffer(),
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return NextResponse.json({ detail: "API service is unavailable." }, { status: 503 });
  }
  const responseHeaders = new Headers();
  for (const name of ["content-type", "cache-control", "content-disposition", "x-request-id"]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return new NextResponse([204, 304].includes(upstream.status) ? null : upstream.body, { status: upstream.status, headers: responseHeaders });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
