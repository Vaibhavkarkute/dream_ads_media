"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Building2, Eye, EyeOff, ShieldCheck } from "lucide-react";

export type AuthMode = "signin" | "customer-signup" | "vendor-signup" | "forgot-password" | "verify-otp";

const portalPaths: Record<string, string> = {
  customer: "/customer-portal",
  vendor: "/vendor-portal",
  staff: "/staff-portal",
  owner: "/owner-admin-portal",
  developer: "/developer-portal",
};

function backendPortal(portal: string): string {
  return portal === "staff" || portal === "owner" || portal === "developer" ? "admin" : portal;
}

function safeReturnPath(value: string | null): string {
  if (!value || !value.startsWith('/') || value.startsWith('//') || value.includes('\\') || /[\u0000-\u001f]/.test(value)) {
    return '';
  }
  try {
    const destination = new URL(value, window.location.origin);
    if (destination.origin !== window.location.origin) return '';
    return `${destination.pathname}${destination.search}${destination.hash}`;
  } catch {
    return '';
  }
}

function normalizeMobileNumber(value: string): string {
  const trimmed = value.trim();
  const digits = trimmed.replace(/\D/g, "");
  const normalized = trimmed.startsWith("+")
    ? `+${digits}`
    : trimmed.startsWith("00")
      ? `+${digits.slice(2)}`
      : digits.length === 10
        ? `+91${digits}`
        : digits.length === 11 && digits.startsWith("0")
          ? `+91${digits.slice(1)}`
        : digits.length === 12 && digits.startsWith("91")
          ? `+${digits}`
          : "";

  if (!/^\+[1-9][0-9]{7,14}$/.test(normalized)) {
    throw new Error("Enter a valid mobile number. Use 10 digits for India or include your country code, such as +919876543210.");
  }
  return normalized;
}

function readableAuthError(detail: unknown): string {
  if (typeof detail !== "string") return "We could not complete that request.";
  if (detail.includes("Invalid or expired verification code") || detail.includes("six-digit authenticator code")) {
    return "That code is invalid, expired, or has been replaced by a newer code. Request a fresh code and enter the latest six digits within five minutes.";
  }
  return detail;
}

export default function AuthForm({ mode }: { mode: AuthMode }) {
  const router = useRouter();
  const [portal, setPortal] = useState("customer");
  const [returnTo, setReturnTo] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [devCode, setDevCode] = useState("");
  const [emailPrefill, setEmailPrefill] = useState("");

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const requestedPortal = query.get("portal");
    const fromPath = safeReturnPath(query.get("from"));
    if (requestedPortal === "admin") {
      setPortal(fromPath.startsWith("/developer-portal") ? "developer" : fromPath.startsWith("/owner-admin-portal") ? "owner" : "staff");
    } else if (requestedPortal && portalPaths[requestedPortal]) {
      setPortal(requestedPortal);
    }
    setReturnTo(fromPath);
    setEmailPrefill(query.get("email") || "");
    if (mode === "verify-otp") {
      const code = window.sessionStorage.getItem("dreams:development-otp");
      if (code) {
        setDevCode(code);
        window.sessionStorage.removeItem("dreams:development-otp");
      }
    }
  }, [mode]);

  async function requestCode(purpose: "login" | "registration" | "password_reset", email?: string) {
    const form = document.querySelector<HTMLFormElement>("form");
    const address = email || (form && new FormData(form).get("email"))?.toString() || "";
    if (!address) { setError("Enter your account email first."); return; }
    setBusy(true); setError(""); setMessage(""); setDevCode("");
    try {
      const response = await fetch("/api/auth/request-otp", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: address, portal: backendPortal(portal), purpose }) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not request a code.");
      setMessage("If this account is eligible, a one-time code has been sent to its registered mobile number. It expires in five minutes; requesting another code replaces the previous one.");
      if (typeof result.debug_code === "string") setDevCode(result.debug_code);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Could not request a code."); }
    finally { setBusy(false); }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    const form = new FormData(event.currentTarget);
    const data = Object.fromEntries(form.entries()) as Record<string, string>;
    if (mode === "customer-signup" || mode === "vendor-signup") {
      try {
        data.phone = normalizeMobileNumber(data.phone || "");
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Enter a valid mobile number.");
        setBusy(false);
        return;
      }
    }
    if ((mode === "customer-signup" || mode === "vendor-signup") && data.password !== data.confirm_password) {
      setError("Passwords do not match.");
      setBusy(false);
      return;
    }
    try {
      let action: string;
      let body: Record<string, string>;
      if (mode === "signin") {
        action = "signin";
        body = { ...data, portal: backendPortal(portal) };
        if (portal === "staff" || portal === "owner" || portal === "developer") body.requested_staff_role = portal;
        delete body.confirm_password;
      } else if (mode === "customer-signup" || mode === "vendor-signup") {
        action = "signup";
        body = { ...data, portal: mode === "customer-signup" ? "customer" : "vendor", full_name: data.full_name || data.business_name, company: data.company || data.business_name };
        delete body.business_name;
        delete body.confirm_password;
      } else if (mode === "forgot-password") {
        action = "request-otp";
        body = { email: data.email, purpose: "password_reset", portal: backendPortal(portal) };
      } else {
        action = "verify-otp";
        body = { ...data, portal, purpose: new URLSearchParams(window.location.search).get("purpose") || "registration" };
      }

      const response = await fetch(`/api/auth/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(readableAuthError(result.detail));

      if (mode === "signin") {
        const isInternalAdmin = result.portal === "admin";
        const destination = result.role === "developer"
          ? "/developer-portal"
          : (isInternalAdmin ? portalPaths[result.role === "owner" ? "owner" : "staff"] : returnTo || portalPaths[result.portal]) || "/customer-portal";
        router.replace(destination);
        router.refresh();
      } else if (mode === "vendor-signup" || mode === "customer-signup") {
        if (typeof result.debug_code === "string") {
          window.sessionStorage.setItem("dreams:development-otp", result.debug_code);
        }
        router.push(`/auth/verify-otp?email=${encodeURIComponent(data.email)}&portal=${mode === "vendor-signup" ? "vendor" : "customer"}&purpose=registration`);
      } else if (mode === "forgot-password") {
        router.push(`/auth/verify-otp?email=${encodeURIComponent(data.email)}&portal=${portal}&purpose=password_reset`);
      } else {
        if (result.portal === "vendor") setMessage("Your mobile is verified. The compliance team must approve the permit before vendor tools are available.");
        else if (result.password_reset) setMessage("Password updated. You can now sign in with your new password.");
        else { router.replace("/customer-portal"); router.refresh(); }
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "A network error occurred. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  const title = {
    signin: "Welcome back",
    "customer-signup": "Create your advertiser account",
    "vendor-signup": "Join as a media partner",
    "forgot-password": "Recover your account",
    "verify-otp": "Verify your contact",
  }[mode];
  const description = {
    signin: "Sign in to plan campaigns, manage inventory, and track execution.",
    "customer-signup": "Create a workspace for your campaigns and billing details.",
    "vendor-signup": "Start a compliance review for your outdoor media business.",
    "forgot-password": "Enter your account email to request secure recovery instructions.",
    "verify-otp": "Enter the one-time code sent to your verified phone or email.",
  }[mode];

  return (
    <main className="min-h-screen bg-[#0b1117] px-4 py-10 text-slate-100 sm:px-6">
      <div className="mx-auto flex min-h-[calc(100vh-5rem)] max-w-6xl items-center justify-center gap-14">
        <aside className="hidden max-w-md lg:block">
          <Link href="/" className="mb-12 inline-flex items-center gap-3 text-white">
            <span className="grid h-11 w-11 place-items-center rounded-2xl bg-amber-400 text-lg font-black text-slate-950">D</span>
            <span className="font-semibold tracking-wide">Dreams<span className="text-amber-400">Adverstings</span></span>
          </Link>
          <div className="mt-8 space-y-6">
            <span className="inline-flex items-center gap-2 rounded-full border border-amber-400/25 bg-amber-400/10 px-3 py-1.5 text-xs font-semibold uppercase tracking-[.16em] text-amber-300"><ShieldCheck size={14} /> Secure workspace access</span>
            <h1 className="text-4xl font-semibold leading-tight tracking-tight">Make every outdoor impression count.</h1>
            <p className="text-base leading-7 text-slate-400">Discover verified media, coordinate campaign execution, and keep the details of every booking in one place.</p>
            <div className="rounded-2xl border border-white/10 bg-white/[.04] p-5 text-sm text-slate-300">
              <div className="mb-2 flex items-center gap-2 font-semibold text-white"><Building2 size={16} className="text-amber-400" /> Built for the whole campaign team</div>
              <p className="leading-6 text-slate-400">Advertisers, media owners, operations, and finance each get access to the tools their role needs.</p>
            </div>
          </div>
        </aside>

        <section className="w-full max-w-[470px] rounded-3xl border border-white/10 bg-[#111a23] p-6 shadow-[0_30px_100px_-45px_rgba(0,0,0,.9)] sm:p-9">
          <Link href="/" className="mb-7 inline-flex items-center gap-2 text-xs font-semibold text-slate-400 hover:text-white lg:hidden"><ArrowLeft size={14} /> Back to marketplace</Link>
          <div className="mb-7">
            <div className="mb-5 grid h-11 w-11 place-items-center rounded-2xl bg-amber-400 text-lg font-black text-slate-950 lg:hidden">D</div>
            <h2 className="text-2xl font-semibold tracking-tight text-white">{title}</h2>
            <p className="mt-2 text-sm leading-6 text-slate-400">{description}</p>
          </div>

          {mode === "signin" && (
            <div className="mb-6 grid grid-cols-2 gap-1 rounded-xl border border-white/10 bg-black/20 p-1 sm:grid-cols-3 lg:grid-cols-5">
              {["customer", "vendor", "staff", "owner", "developer"].map((value) => (
                <button key={value} type="button" onClick={() => { setPortal(value); setError(""); setMessage(""); }} className={`rounded-lg px-2 py-2.5 text-xs font-semibold capitalize transition ${portal === value ? "bg-amber-400 text-slate-950" : "text-slate-400 hover:text-white"}`}>{value}</button>
              ))}
            </div>
          )}

          <form onSubmit={submit} className="space-y-4">
            {(mode === "customer-signup" || mode === "vendor-signup") && (
              <>
                {mode === "customer-signup" ? <Field label="Full name" name="full_name" autoComplete="name" required /> : <Field label="Business name" name="business_name" autoComplete="organization" required />}
                {mode === "customer-signup" && <Field label="Company or organization" name="company" autoComplete="organization" required />}
              </>
            )}
            {(mode === "signin" || mode === "customer-signup" || mode === "vendor-signup" || mode === "forgot-password" || mode === "verify-otp") && <Field label="Work email" name="email" type="email" autoComplete="email" defaultValue={mode === "verify-otp" ? emailPrefill : undefined} required />}
            {(mode === "customer-signup" || mode === "vendor-signup") && <Field label="Mobile number" name="phone" type="tel" autoComplete="tel-national" inputMode="tel" placeholder="98765 43210" required helper="India numbers: enter 10 digits. For other countries, include + and the country code." />}
            {(mode === "signin" || mode === "customer-signup" || mode === "vendor-signup") && (
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300" htmlFor="password">Password</label>
                <div className="relative">
                  <input id="password" name="password" type={showPassword ? "text" : "password"} autoComplete={mode === "signin" ? "current-password" : "new-password"} minLength={mode === "signin" ? 8 : 12} required className="auth-input pr-11" />
                  <button type="button" onClick={() => setShowPassword(!showPassword)} aria-label={showPassword ? "Hide password" : "Show password"} className="absolute inset-y-0 right-3 text-slate-500 hover:text-slate-200">{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button>
                </div>
              </div>
            )}
            {(mode === "customer-signup" || mode === "vendor-signup") && <Field label="Confirm password" name="confirm_password" type="password" autoComplete="new-password" minLength={12} required />}
            {mode === "signin" && (portal === "staff" || portal === "owner" || portal === "developer") && <><Field label="WhatsApp one-time code" name="two_factor_pin" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" required /><button type="button" disabled={busy} onClick={() => requestCode("login")} className="text-xs font-semibold text-amber-300 hover:text-amber-200 disabled:opacity-50">{busy ? "Requesting code…" : devCode ? "Send a new code" : "Send code to registered mobile"}</button></>}
            {mode === "vendor-signup" && <><Field label="GSTIN (optional)" name="gstin" maxLength={15} helper="15 characters, for example 27AAPFU0939F1ZV. The first two digits set your GST state." /><Field label="Municipal media permit reference" name="pmc_license" required /><p className="text-xs leading-5 text-slate-500">Banking information and identity documents are collected only through the secure compliance onboarding flow.</p></>}
            {mode === "customer-signup" && <Field label="GSTIN (optional)" name="gstin" maxLength={15} helper="15 characters, for example 27AAPFU0939F1ZV. The first two digits set your GST state." />}
            {mode === "forgot-password" && <button type="button" onClick={() => { const typed = document.querySelector<HTMLInputElement>("input[name=email]")?.value.trim() || ""; router.push(`/auth/verify-otp?purpose=password_reset&portal=${encodeURIComponent(portal)}${typed ? `&email=${encodeURIComponent(typed)}` : ""}`); }} className="text-left text-xs font-semibold text-amber-300 hover:text-amber-200">I already have a verification code</button>}
            {mode === "verify-otp" && <><Field label="Verification code" name="code" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" minLength={6} maxLength={6} required />{new URLSearchParams(typeof window === "undefined" ? "" : window.location.search).get("purpose") === "registration" && <button type="button" disabled={busy} onClick={() => requestCode("registration")} className="text-xs font-semibold text-amber-300 hover:text-amber-200 disabled:opacity-60">{busy ? "Requesting code…" : "Resend verification code"}</button>}{new URLSearchParams(typeof window === "undefined" ? "" : window.location.search).get("purpose") === "password_reset" && <Field label="New password" name="new_password" type="password" minLength={12} required />}</>}

            {error && <p role="alert" className="rounded-xl border border-rose-400/20 bg-rose-400/10 px-3 py-2.5 text-sm text-rose-200">{error}</p>}
            {message && <p role="status" className="rounded-xl border border-emerald-400/20 bg-emerald-400/10 px-3 py-2.5 text-sm leading-6 text-emerald-200">{message}</p>}
            {devCode && <p className="rounded-xl border border-amber-400/20 bg-amber-400/10 px-3 py-2 text-sm text-amber-100">Development code: <strong>{devCode}</strong></p>}

            <button disabled={busy} className="flex w-full items-center justify-center gap-2 rounded-xl bg-amber-400 px-4 py-3.5 text-sm font-bold text-slate-950 transition hover:bg-amber-300 disabled:cursor-wait disabled:opacity-60">
              {busy ? "Please wait…" : mode === "signin" ? "Sign in" : mode === "customer-signup" || mode === "vendor-signup" ? "Create account" : mode === "forgot-password" ? "Request recovery" : "Verify code"}
              {!busy && <ArrowRight size={16} />}
            </button>
          </form>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-5 text-xs text-slate-400">
            {mode === "signin" ? <><Link href="/auth/forgot-password" className="hover:text-amber-300">Forgot password?</Link><Link href="/auth/signup/customer" className="font-semibold text-amber-300 hover:text-amber-200">Create account</Link></> : <><Link href="/auth/signin" className="hover:text-amber-300">Already have an account? Sign in</Link>{mode === "customer-signup" && <Link href="/auth/signup/vendor" className="font-semibold text-amber-300 hover:text-amber-200">Join as a partner</Link>}</>}
          </div>
          <p className="mt-5 text-center text-[11px] leading-5 text-slate-500">By continuing, you agree to our Terms of Service and Privacy Policy.</p>
        </section>
      </div>
    </main>
  );
}

function Field(props: { label: string; name: string; type?: string; autoComplete?: string; required?: boolean; minLength?: number; maxLength?: number; inputMode?: "text" | "numeric" | "email" | "tel" | "search" | "url" | "none" | "decimal"; pattern?: string; defaultValue?: string; placeholder?: string; helper?: string }) {
  return (
    <div>
      <label className="mb-1.5 block text-xs font-semibold text-slate-300" htmlFor={props.name}>{props.label}</label>
      <input id={props.name} name={props.name} type={props.type || "text"} autoComplete={props.autoComplete} defaultValue={props.defaultValue} placeholder={props.placeholder} required={props.required} minLength={props.minLength} maxLength={props.maxLength} inputMode={props.inputMode} pattern={props.pattern} className="auth-input" />
      {props.helper && <p className="mt-1.5 text-xs leading-5 text-slate-500">{props.helper}</p>}
    </div>
  );
}
