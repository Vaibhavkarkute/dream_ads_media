import { NextRequest, NextResponse } from "next/server";

type Claims = {
  sub?: string;
  type?: string;
  exp?: number;
  role?: string;
  portal_scope?: string;
  kyc_status?: string;
  permissions?: string[];
};

function decodeBase64Url(value: string): Uint8Array<ArrayBuffer> {
  const base64 = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = base64.padEnd(Math.ceil(base64.length / 4) * 4, "=");
  const binary = atob(padded);
  const bytes = new Uint8Array(new ArrayBuffer(binary.length));
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes;
}

async function verifyAccessToken(token: string): Promise<Claims | null> {
  const secret = process.env.JWT_SECRET_KEY;
  if (!secret) return null;
  const segments = token.split(".");
  if (segments.length !== 3) return null;

  try {
    const header = JSON.parse(new TextDecoder().decode(decodeBase64Url(segments[0])));
    if (header.alg !== "HS256" || header.typ !== "JWT") return null;
    const key = await crypto.subtle.importKey(
      "raw",
      new TextEncoder().encode(secret),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["verify"],
    );
    const valid = await crypto.subtle.verify(
      "HMAC",
      key,
      decodeBase64Url(segments[2]),
      new TextEncoder().encode(`${segments[0]}.${segments[1]}`),
    );
    if (!valid) return null;
    const claims = JSON.parse(new TextDecoder().decode(decodeBase64Url(segments[1]))) as Claims;
    if (claims.type !== "access" || typeof claims.sub !== "string" || !claims.sub) return null;
    if (typeof claims.exp !== "number" || claims.exp <= Math.floor(Date.now() / 1000)) return null;
    return claims;
  } catch {
    return null;
  }
}

function loginRedirect(request: NextRequest, portal: string) {
  const destination = new URL("/auth/signin", request.url);
  destination.searchParams.set("portal", portal);
  destination.searchParams.set("from", `${request.nextUrl.pathname}${request.nextUrl.search}`);
  return NextResponse.redirect(destination);
}

export async function middleware(request: NextRequest) {
  const path = request.nextUrl.pathname;
  const portal = path.startsWith("/customer-portal")
    ? "customer"
    : path.startsWith("/vendor-portal")
      ? "vendor"
      : "admin";
  const claims = await verifyAccessToken(request.cookies.get("dreams_access")?.value ?? "");
  if (!claims) return loginRedirect(request, portal);

  if (portal === "customer" && claims.portal_scope !== "CUSTOMER") {
    return loginRedirect(request, "customer");
  }
  if (portal === "vendor" && (claims.portal_scope !== "VENDOR" || claims.kyc_status !== "APPROVED")) {
    const destination = new URL("/auth/pending-approval", request.url);
    return NextResponse.redirect(destination);
  }
  if (portal === "admin") {
    const allowedScope = claims.portal_scope === "ADMIN" || claims.portal_scope === "STAFF";
    const hasPermission = claims.role === "owner" || (Array.isArray(claims.permissions) && claims.permissions.length > 0);
    if (!allowedScope || !hasPermission) return loginRedirect(request, "admin");
    if (path.startsWith("/developer-portal") && claims.role !== "developer" && claims.role !== "owner") {
      return NextResponse.redirect(new URL("/staff-portal", request.url));
    }
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/customer-portal/:path*", "/vendor-portal/:path*", "/owner-admin-portal/:path*", "/staff-portal/:path*", "/developer-portal/:path*"],
};
