import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { WaitlistForm, useSignupStatus } from "@/components/Waitlist";
import { BrandMark } from "@/components/BrandMark";
import { CLUB_DOG } from "@/lib/photos";
import { LegalLinks } from "@/pages/Legal";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, apiPost } from "@/lib/api";
import { beginSession } from "@/lib/session";

function AuthLayout({ children }: { children: React.ReactNode }) {
  return <div className="grid min-h-dvh bg-canvas lg:grid-cols-[1.05fr_1fr]">
    <aside className="relative hidden flex-col justify-between overflow-hidden bg-forest p-12 text-cream lg:flex">
      <img src={CLUB_DOG.forest} alt="" className="absolute inset-0 size-full object-cover object-[60%_center]" aria-hidden />
      <div className="absolute inset-0 bg-gradient-to-t from-forest via-forest/55 to-forest/30" aria-hidden />
      <div className="relative z-10 flex items-center gap-3"><BrandMark className="ring-1 ring-cream/20" /><span className="font-heading text-xl">Wild Hound Club</span></div>
      <div className="relative z-10 max-w-md"><img src="/api/brand/logo-512.png" alt="Wild Hound Club" className="mb-6 size-20 rounded-xl shadow-lg ring-1 ring-cream/15" data-testid="auth-hero-logo" />
        <h1 className="text-4xl leading-tight font-semibold">Train for the trail, one skill at a time.</h1>
        <p className="mt-4 text-cream/80">Fourteen structured skills, four levels each, practice logs and trail rewards for every dog in your pack.</p>
      </div>
    </aside>
    <main className="flex flex-col items-center justify-center gap-6 px-4 py-10">
      <div className="flex items-center gap-2.5 lg:hidden"><BrandMark className="size-14 rounded-xl" /><span className="font-heading text-xl text-forest">Wild Hound Club</span></div>
      {children}<p className="max-w-sm text-center text-xs text-sage">By creating an account you agree to our Terms and Privacy Policy.</p><LegalLinks className="text-xs text-sage" />
    </main>
  </div>;
}

function AuthForm({ mode, closed = false }: { mode: "sign-in" | "sign-up"; closed?: boolean }) {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [checkEmail, setCheckEmail] = useState(false);
  const signingUp = mode === "sign-up";
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const result = await apiPost<{ verification_required?: boolean }>(signingUp ? "/auth/register" : "/auth/login", { email, password, first_name: first, last_name: last });
      if (result.verification_required) { setCheckEmail(true); return; }
      beginSession(); await qc.invalidateQueries({ queryKey: ["local-session"] });
      const redirect = params.get("redirect_url");
      navigate(redirect?.startsWith("/") && !redirect.startsWith("//") ? redirect : "/", { replace: true });
    } catch (e) {
      const detail = e instanceof ApiError ? (e.body as { detail?: string } | null)?.detail : undefined;
      setError(detail === "signups_closed" ? "New memberships are paused. Join the waiting list below." : detail || "Could not sign in. Please try again.");
    } finally { setBusy(false); }
  }
  return <AuthLayout><div className="w-full max-w-sm rounded-2xl border border-sand bg-white p-6 shadow-sm" data-testid={signingUp ? "sign-up-form" : "sign-in-form"}>
    {checkEmail ? <><h2 className="mb-3 font-heading text-2xl text-forest">Check your email</h2><p className="text-sm text-sage">We sent a verification link to {email}. Open it to finish creating your account.</p></> : <>
    <h2 className="mb-5 font-heading text-2xl text-forest">{signingUp ? "Join the pack" : "Welcome back"}</h2>
    <form className="grid gap-4" onSubmit={submit}>
      {signingUp && <div className="grid grid-cols-2 gap-3"><div className="grid gap-1.5"><Label htmlFor="auth-first">First name</Label><Input id="auth-first" value={first} onChange={e => setFirst(e.target.value)} maxLength={60} required /></div><div className="grid gap-1.5"><Label htmlFor="auth-last">Last name</Label><Input id="auth-last" value={last} onChange={e => setLast(e.target.value)} maxLength={60} /></div></div>}
      <div className="grid gap-1.5"><Label htmlFor="auth-email">Email</Label><Input id="auth-email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required /></div>
      <div className="grid gap-1.5"><Label htmlFor="auth-password">Password</Label><Input id="auth-password" type="password" autoComplete={signingUp ? "new-password" : "current-password"} value={password} onChange={e => setPassword(e.target.value)} minLength={signingUp ? 10 : undefined} required /></div>
      {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
      <Button type="submit" disabled={busy}>{busy ? "Please wait…" : signingUp ? "Create account" : "Sign in"}</Button>
    </form>
    {!signingUp && <Link className="mt-4 block text-center text-sm text-forest underline" to="/forgot-password">Forgot your password?</Link>}
    <p className="mt-4 text-center text-sm text-sage">{signingUp ? "Already a member? " : "New to the club? "}<Link className="font-semibold text-forest underline" to={signingUp ? "/sign-in" : "/sign-up"}>{signingUp ? "Sign in" : "Create an account"}</Link></p>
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
  const [email, setEmail] = useState(""); const [sent, setSent] = useState(false); const [error, setError] = useState("");
  async function submit(e: React.FormEvent) { e.preventDefault(); setError(""); try { await apiPost("/auth/password/reset", { email }); setSent(true); } catch { setError("Could not send the reset email. Check your mail configuration and try again."); } }
  return <AuthLayout><div className="w-full max-w-sm rounded-2xl border border-sand bg-white p-6 shadow-sm"><h2 className="mb-3 font-heading text-2xl text-forest">Reset your password</h2>{sent ? <p className="text-sm text-sage">If an account exists for that email, a reset link has been sent.</p> : <form className="grid gap-4" onSubmit={submit}><p className="text-sm text-sage">We’ll email you a link to choose a new password.</p><div className="grid gap-1.5"><Label htmlFor="reset-email">Email</Label><Input id="reset-email" type="email" value={email} onChange={e => setEmail(e.target.value)} required /></div>{error && <p className="text-sm text-destructive">{error}</p>}<Button type="submit">Send reset link</Button></form>}<Link to="/sign-in" className="mt-4 block text-center text-sm text-forest underline">Back to sign in</Link></div></AuthLayout>;
}

export function ResetPasswordPage() {
  const [params] = useSearchParams(); const navigate = useNavigate(); const [password, setPassword] = useState(""); const [message, setMessage] = useState(""); const [error, setError] = useState("");
  async function submit(e: React.FormEvent) { e.preventDefault(); setError(""); try { const r = await apiPost<{detail:string}>("/auth/password/reset/confirm", {uid:params.get("uid"), token:params.get("token"), password}); setMessage(r.detail); } catch (e) { setError(e instanceof ApiError ? ((e.body as {detail?:string})?.detail || "Reset failed") : "Reset failed"); } }
  return <AuthLayout><div className="w-full max-w-sm rounded-2xl border border-sand bg-white p-6 shadow-sm"><h2 className="mb-4 font-heading text-2xl text-forest">Choose a new password</h2>{message ? <><p className="text-sm text-sage">{message}</p><Button className="mt-4 w-full" onClick={() => navigate("/sign-in")}>Sign in</Button></> : <form className="grid gap-4" onSubmit={submit}><div className="grid gap-1.5"><Label htmlFor="new-password">New password</Label><Input id="new-password" type="password" value={password} minLength={10} onChange={e => setPassword(e.target.value)} required /></div>{error && <p className="text-sm text-destructive">{error}</p>}<Button type="submit">Update password</Button></form>}</div></AuthLayout>;
}

export function VerifyEmailPage() {
  const [params] = useSearchParams(); const navigate = useNavigate(); const qc = useQueryClient();
  const [busy, setBusy] = useState(false); const [error, setError] = useState("");
  async function verify() { setBusy(true); setError(""); try { await apiPost("/auth/verify-email", { uid: params.get("uid"), token: params.get("token") }); beginSession(); await qc.invalidateQueries({ queryKey: ["local-session"] }); navigate("/", { replace: true }); } catch (e) { setError(e instanceof ApiError ? ((e.body as {detail?:string})?.detail || "Verification failed") : "Verification failed"); } finally { setBusy(false); } }
  return <AuthLayout><div className="w-full max-w-sm rounded-2xl border border-sand bg-white p-6 shadow-sm"><h2 className="mb-3 font-heading text-2xl text-forest">Verify your email</h2><p className="mb-4 text-sm text-sage">Finish setting up your Wild Hound Club account.</p>{error && <p className="mb-3 text-sm text-destructive">{error}</p>}<Button className="w-full" disabled={busy} onClick={() => void verify()}>{busy ? "Verifying…" : "Verify email"}</Button></div></AuthLayout>;
}

export function SignupsClosedScreen({ onSignOut }: { onSignOut: () => void }) { return <AuthLayout><WaitlistForm /><p className="max-w-sm text-center text-sm text-sage">New memberships are paused. <button type="button" className="font-semibold text-forest underline" onClick={onSignOut}>Sign out</button></p></AuthLayout>; }
