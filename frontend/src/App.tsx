import { Navigate, Route, Routes } from "react-router-dom";
import { Show, useClerk } from "@clerk/react";
import ClerkAuthProvider from "@/components/auth/ClerkAuthProvider";
import AppShell from "@/components/AppShell";
import { Toaster } from "@/components/ui/sonner";
import { ActiveDogProvider } from "@/lib/hooks";
import { OFFLINE_BOOT } from "@/lib/offline";
import Home from "@/pages/Home";
import Skills from "@/pages/Skills";
import SkillDetail from "@/pages/SkillDetail";
import Rewards from "@/pages/Rewards";
import { Booking } from "@/pages/BookingLogged";
import Logged from "@/pages/Logged";
import About from "@/pages/About";
import Dogs from "@/pages/Dogs";
import Account, { AccountSecurity } from "@/pages/Account";
import Admin from "@/pages/Admin";
import { SignInPage, SignUpPage, SignupsClosedScreen } from "@/pages/AuthPages";
import { ApiError } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import Connect from "@/pages/Connect";
import { Explore, FindYourPack } from "@/pages/Community";
import PodDetail from "@/pages/PodDetail";
import Passport from "@/pages/Passport";
import Packing from "@/pages/Packing";
import Shop, { MyOrders } from "@/pages/Shop";
import { PaymentCancel, PaymentSuccess } from "@/pages/Payment";
import Legal from "@/pages/Legal";
import { TermsDialogHost } from "@/components/TermsDialog";

function Protected({ children }: { children: React.ReactNode }) {
  if (OFFLINE_BOOT) return <ActiveDogProvider>{children}</ActiveDogProvider>;
  return (
    <>
      <Show when="signed-in">
        <SignupGate>
          <ActiveDogProvider>{children}</ActiveDogProvider>
        </SignupGate>
      </Show>
      <Show when="signed-out">
        <Navigate to="/sign-in" replace />
      </Show>
    </>
  );
}

/** If sign-ups are closed and this login has no member account yet, show the waiting list instead of the app. */
function SignupGate({ children }: { children: React.ReactNode }) {
  const { error } = useMe();
  const { signOut } = useClerk();
  if (error instanceof ApiError && error.status === 403 && (error.body as { detail?: string } | null)?.detail === "signups_closed")
    return <SignupsClosedScreen onSignOut={() => void signOut({ redirectUrl: "/sign-in" })} />;
  return <>{children}</>;
}

function OfflineNotice() {
  return (
    <p className="p-6 text-sage" data-testid="offline-sign-in-notice">
      You're offline. Connect to the internet to sign in.
    </p>
  );
}

export default function App() {
  return (
    <ClerkAuthProvider>
      <Routes>
        <Route path="/sign-in/*" element={OFFLINE_BOOT ? <OfflineNotice /> : <SignInPage />} />
        <Route path="/sign-up/*" element={OFFLINE_BOOT ? <OfflineNotice /> : <SignUpPage />} />
        <Route path="/legal/:doc" element={<Legal />} />
        <Route path="/payment/success" element={<PaymentSuccess />} />
        <Route path="/payment/cancel" element={<PaymentCancel />} />
        <Route
          path="/admin"
          element={
            <Protected>
              <Admin />
            </Protected>
          }
        />
        <Route
          element={
            <Protected>
              <AppShell />
            </Protected>
          }
        >
          <Route path="/" element={<Home />} />
          <Route path="/skills" element={<Skills />} />
          <Route path="/skills/:slug" element={<SkillDetail />} />
          <Route path="/rewards" element={<Rewards />} />
          <Route path="/booking" element={<Booking />} />
          <Route path="/logged" element={<Logged />} />
          <Route path="/about" element={<About />} />
          <Route path="/connect" element={<Connect />} />
          <Route path="/connect/pods/:podId" element={<PodDetail />} />
          <Route path="/connect/pack" element={<FindYourPack />} />
          <Route path="/explore" element={<Explore />} />
          <Route path="/explore/packing" element={<Packing />} />
          <Route path="/progress/passport" element={<Passport />} />
          <Route path="/shop" element={<Shop />} />
          <Route path="/shop/orders" element={<MyOrders />} />
          <Route path="/dogs" element={<Dogs />} />
          <Route path="/account" element={<Account />} />
          <Route path="/account/security/*" element={<AccountSecurity />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <Toaster richColors />
      <TermsDialogHost />
    </ClerkAuthProvider>
  );
}
