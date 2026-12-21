import { SignIn, SignUp } from "@clerk/react";
import { BrandMark } from "@/components/BrandMark";
import { CLUB_DOG } from "@/lib/photos";
import { LegalLinks } from "@/pages/Legal";

function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh bg-canvas lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-forest p-12 text-cream lg:flex">
        <img src={CLUB_DOG.forest} alt="" className="absolute inset-0 size-full object-cover object-[60%_center]" aria-hidden />
        <div className="absolute inset-0 bg-gradient-to-t from-forest via-forest/55 to-forest/30" aria-hidden />
        <div className="relative z-10 flex items-center gap-3">
          <BrandMark className="ring-1 ring-cream/20" />
          <span className="font-heading text-xl">Wild Hound Club</span>
        </div>
        <div className="relative z-10 max-w-md">
          <img src="/api/brand/logo-512.png" alt="Wild Hound Club" className="mb-6 size-20 rounded-xl shadow-lg ring-1 ring-cream/15" data-testid="auth-hero-logo" />
          <h1 className="text-4xl leading-tight font-semibold">Train for the trail, one skill at a time.</h1>
          <p className="mt-4 text-cream/80">
            Fourteen structured skills, four levels each, practice logs and trail rewards for every dog in your pack.
          </p>
        </div>
      </aside>
      <main className="flex flex-col items-center justify-center gap-6 px-4 py-10">
        <div className="flex items-center gap-2.5 lg:hidden">
          <BrandMark className="size-14 rounded-xl" />
          <span className="font-heading text-xl text-forest">Wild Hound Club</span>
        </div>
        {children}
        <p className="max-w-sm text-center text-xs text-sage" data-testid="auth-legal-note">
          By creating an account you agree to our Terms and Privacy Policy.
        </p>
        <LegalLinks className="text-xs text-sage" />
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
