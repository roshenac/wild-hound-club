import { SignIn, SignUp } from "@clerk/react";
import { BrandMark } from "@/components/BrandMark";

function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh bg-canvas lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-forest p-12 text-cream lg:flex">
        <div className="flex items-center gap-3">
          <BrandMark className="ring-1 ring-cream/20" />
          <span className="font-heading text-xl">Wild Hound Club</span>
        </div>
        <div className="relative z-10 max-w-md">
          <img src="/api/brand/logo-512.png" alt="Wild Hound Club" className="mb-8 size-40 rounded-2xl shadow-lg ring-1 ring-cream/15" data-testid="auth-hero-logo" />
          <h1 className="text-4xl leading-tight font-semibold">Train for the trail, one skill at a time.</h1>
          <p className="mt-4 text-cream/80">
            Fourteen structured skills, four levels each, practice logs and trail rewards for every dog in your pack.
          </p>
        </div>
        <svg className="absolute right-0 bottom-0 left-0 w-full text-forest-soft/60" viewBox="0 0 600 200" preserveAspectRatio="none" aria-hidden>
          <path d="M0 200 L0 140 L90 70 L150 120 L240 30 L330 130 L410 80 L500 140 L600 90 L600 200 Z" fill="currentColor" />
        </svg>
      </aside>
      <main className="flex flex-col items-center justify-center gap-6 px-4 py-10">
        <div className="flex items-center gap-2.5 lg:hidden">
          <BrandMark className="size-14 rounded-xl" />
          <span className="font-heading text-xl text-forest">Wild Hound Club</span>
        </div>
        {children}
      </main>
    </div>
  );
}

export function SignInPage() {
  return (
    <AuthLayout>
      <div data-testid="sign-in-form">
        <SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" withSignUp />
      </div>
    </AuthLayout>
  );
}

export function SignUpPage() {
  return (
    <AuthLayout>
      <div data-testid="sign-up-form">
        <SignUp routing="path" path="/sign-up" signInUrl="/sign-in" />
      </div>
    </AuthLayout>
  );
}
