import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { WaitlistForm, useSignupStatus } from "@/components/Waitlist";
import { BrandMark } from "@/components/BrandMark";
import { CLUB_DOG } from "@/lib/photos";
import { LegalLinks } from "@/pages/Legal";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, apiPost } from "@/lib/api";
import { capitalizeName } from "@/lib/names";

const AUTH_ERRORS: Record<string, string> = {
  not_wildhound_member: "Account not found. Please register for Wild Hound Club before signing in.",
  email_already_registered: "An account already exists for this email. Please sign in or contact the club team.",
  email_required: "Enter your email address before registering.",
  email_not_registered: "This email isn't registered with Wild Hound Club. Create an account first.",
  registration_not_approved: "Your account is not ready yet. Please finish signup and confirm your email.",
  account_needs_admin_help: "Please contact the club team to link your account.",
  account_mismatch: "Authentik signed you in with a different email. Sign out of Authentik and try again.",
  account_disabled: "This account is disabled. Please contact the club team.",
  unavailable: "Sign-in is unavailable right now. Please try again shortly.",
  cancelled: "Sign-in was cancelled.",
  failed: "Sign-in could not be completed. Please try again.",
};

function AuthLayout({ children }: { children: React.ReactNode }) {
  return <div className="grid min-h-dvh bg-canvas lg:grid-cols-[1.05fr_1fr]">
    <aside className="relative hidden flex-col justify-between overflow-hidden bg-forest p-12 text-cream lg:flex">
      <img src={CLUB_DOG.forest} alt="" className="absolute inset-0 size-full object-cover object-[60%_center]" aria-hidden />
      <div className="absolute inset-0 bg-gradient-to-t from-forest via-forest/55 to-forest/30" aria-hidden />
      <div className="relative z-10 flex items-center gap-3"><BrandMark className="ring-1 ring-cream/20" /><span className="font-heading text-xl">Wild Hound Club</span></div>
      <div className="relative z-10 max-w-md"><img src="/api/brand/logo-512.png" alt="Wild Hound Club" className="mb-6 size-20 rounded-xl shadow-lg ring-1 ring-cream/15" data-testid="auth-hero-logo" />
        <h1 className="text-4xl leading-tight font-semibold">Train for the trail, one skill at a time.</h1>
        <p className="mt-4 text-cream/80">Fourteen structured skills, four levels each, and practice logs for every dog in your pack.</p>
      </div>
    </aside>
    <main className="flex flex-col items-center justify-center gap-6 px-4 py-10">
      <div className="flex items-center gap-2.5 lg:hidden"><BrandMark className="size-14 rounded-xl" /><span className="font-heading text-xl text-forest">Wild Hound Club</span></div>
      {children}<p className="max-w-sm text-center text-xs text-sage">By using Wild Hound Club you agree to our Terms and Privacy Policy.</p><LegalLinks className="text-xs text-sage" />
    </main>
  </div>;
}

function AuthForm({ mode, closed = false }: { mode: "sign-in" | "sign-up"; closed?: boolean }) {
  const [params] = useSearchParams();
  const [email, setEmail] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [requestSubmitted, setRequestSubmitted] = useState(false);
  const signingUp = mode === "sign-up";
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      if (!signingUp) {
        const redirect = params.get("redirect_url");
        const safeRedirect = redirect?.startsWith("/") && !redirect.startsWith("//") ? redirect : "/";
        window.location.assign(`/api/auth/login?email=${encodeURIComponent(email)}&redirect_url=${encodeURIComponent(safeRedirect)}&remember=${rememberMe ? "1" : "0"}`);
        return;
      }
      if (signingUp) {
        await apiPost<{ request_pending: boolean; already_pending: boolean }>("/auth/register", { email, first_name: first, last_name: last });
        setRequestSubmitted(true);
        return;
      }
    } catch (e) {
      const detail = e instanceof ApiError ? (e.body as { detail?: string } | null)?.detail : undefined;
      setError(detail === "signups_closed" ? "New memberships are paused. Join the waiting list below." : detail || "Could not sign in. Please try again.");
    } finally { setBusy(false); }
  }
  return <AuthLayout><div className="w-full max-w-sm rounded-2xl border border-sand bg-white p-6 shadow-sm" data-testid={signingUp ? "sign-up-form" : "sign-in-form"}>
    {requestSubmitted ? <><h2 className="mb-3 font-heading text-2xl text-forest">Request sent</h2><p className="text-sm text-sage">Your registration request has been sent to the club admins for review.</p><p className="my-4 rounded-xl border-2 border-[#D9B451] bg-[#FBF1CE] px-4 py-3 text-center text-base font-bold text-forest">Please allow up to 48 hours for review.</p><p className="text-sm text-sage">If approved, we’ll email you the next steps to set up your account.</p></> : <>
    <h2 className="mb-5 font-heading text-2xl text-forest">{signingUp ? "Join the pack" : "Welcome back"}</h2>
    {signingUp && params.get("signup_error") === "unavailable" && <p className="mb-4 text-sm text-destructive" role="alert">Signup is not configured right now. Please try again later.</p>}
    {signingUp && params.get("signup_error") === "closed" && <p className="mb-4 text-sm text-destructive" role="alert">New memberships are paused. Join the waiting list below.</p>}
    <form className="grid gap-4" onSubmit={submit}>
      {signingUp && <div className="grid grid-cols-2 gap-3"><div className="grid gap-1.5"><Label htmlFor="auth-first">First name</Label><Input id="auth-first" value={first} onChange={e => setFirst(e.target.value)} onBlur={e => setFirst(capitalizeName(e.target.value))} autoCapitalize="words" maxLength={60} required /></div><div className="grid gap-1.5"><Label htmlFor="auth-last">Last name</Label><Input id="auth-last" value={last} onChange={e => setLast(e.target.value)} onBlur={e => setLast(capitalizeName(e.target.value))} autoCapitalize="words" maxLength={60} /></div></div>}
      <div className="grid gap-1.5"><Label htmlFor="auth-email">Email</Label><Input id="auth-email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required /></div>
      {!signingUp && <label className="flex items-center gap-2 text-sm text-forest">
        <input type="checkbox" checked={rememberMe} onChange={e => setRememberMe(e.target.checked)} className="size-4 accent-forest" data-testid="remember-me-checkbox" />
        Keep me signed in on this device for 30 days
      </label>}
      {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
      {!signingUp && params.get("auth_error") && <p className="text-sm text-destructive" role="alert">{AUTH_ERRORS[params.get("auth_error")!] || "Sign-in could not be completed. Please try again."}</p>}
      <Button type="submit" disabled={busy}>{busy ? "Please wait…" : signingUp ? "Send registration request" : "Log in"}</Button>
    </form>
    {!closed && <Button type="button" variant="outline" className="mt-3 w-full" onClick={() => window.location.assign(`/api/auth/enroll?email=${encodeURIComponent(email)}`)}>Register</Button>}
    {signingUp && <p className="mt-2 text-center text-xs text-sage">Try the new Authentik signup flow with CAPTCHA and email confirmation.</p>}
    {!signingUp && <Link className="mt-4 block text-center text-sm text-forest underline" to="/forgot-password">Forgot your password? Authentik manages recovery.</Link>}
    {signingUp && <p className="mt-4 text-center text-sm text-sage">Already a member? <Link className="font-semibold text-forest underline" to="/sign-in">Sign in</Link></p>}
    {closed && <p className="mt-3 text-center text-sm text-sage">New memberships are paused. <Link to="/sign-up" className="font-semibold text-forest underline">Join the waiting list</Link></p>}
    </>}</div></AuthLayout>;
}

export function SignInPage() {
  const { data } = useSignupStatus();
  return <AuthForm mode="sign-in" closed={data?.open === false} />;
}

export function SignUpPage() {
  const { data, isLoading } = useSignupStatus();
  if (!isLoading && data?.open !== false) return <AuthForm mode="sign-up" />;
  return <AuthLayout>{isLoading ? <div className="h-96 w-full max-w-sm animate-pulse rounded-2xl bg-cream" /> : <><WaitlistForm /><p className="text-sm text-sage">Already a member? <Link to="/sign-in" className="font-semibold text-forest underline" data-testid="waitlist-sign-in-link">Sign in</Link></p></>}</AuthLayout>;
}

export function ForgotPasswordPage() {
  return <AuthLayout><div className="w-full max-w-sm rounded-2xl border border-sand bg-white p-6 shadow-sm"><h2 className="mb-3 font-heading text-2xl text-forest">Reset your password</h2><p className="text-sm text-sage">Password recovery is managed securely by Authentik.</p><Button className="mt-4 w-full" onClick={() => window.location.assign("/api/auth/recovery")}>Continue to Authentik recovery</Button><Link to="/sign-in" className="mt-4 block text-center text-sm text-forest underline">Back to sign in</Link></div></AuthLayout>;
}

export function ResetPasswordPage() {
  return <ForgotPasswordPage />;
}

export function SignupsClosedScreen({ onSignOut }: { onSignOut: () => void }) { return <AuthLayout><WaitlistForm /><p className="max-w-sm text-center text-sm text-sage">New memberships are paused. <button type="button" className="font-semibold text-forest underline" onClick={onSignOut}>Sign out</button></p></AuthLayout>; }
