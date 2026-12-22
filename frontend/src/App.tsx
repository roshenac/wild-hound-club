import { useEffect, useRef } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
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
import { ForgotPasswordPage, ResetPasswordPage, SignInPage, SignUpPage, SignupsClosedScreen } from "@/pages/AuthPages";
import { ApiError } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import { apiGet } from "@/lib/api";
import { endSession } from "@/lib/session";
import Connect from "@/pages/Connect";
import { Explore, FindYourPack } from "@/pages/Community";
import PodDetail from "@/pages/PodDetail";
import Passport from "@/pages/Passport";
import Packing from "@/pages/Packing";
import Shop, { MyOrders } from "@/pages/Shop";
import { PaymentCancel, PaymentSuccess } from "@/pages/Payment";
import Legal from "@/pages/Legal";
import Notifications from "@/pages/Notifications";
import Welcome from "@/pages/Welcome";
import { TermsDialogHost } from "@/components/TermsDialog";
import { beginSession } from "@/lib/session";

function Protected({ children }: { children: React.ReactNode }) {
  const sessionMarked = useRef(false);
  const { data, isLoading } = useQuery({ queryKey: ["local-session"], queryFn: () => apiGet<{authenticated:boolean}>("/auth/session"), staleTime: 30_000, enabled: !OFFLINE_BOOT });
  useEffect(() => {
    if (!OFFLINE_BOOT && data?.authenticated && !sessionMarked.current) {
      sessionMarked.current = true;
      beginSession();
    }
  }, [data?.authenticated]);
  if (OFFLINE_BOOT) return <ActiveDogProvider>{children}</ActiveDogProvider>;
  if (isLoading) return null;
  if (!data?.authenticated) return <Navigate to="/sign-in" replace />;
  return <SignupGate><ActiveDogProvider>{children}</ActiveDogProvider></SignupGate>;
}

/** If sign-ups are closed and this login has no member account yet, show the waiting list instead of the app. */
function SignupGate({ children }: { children: React.ReactNode }) {
  const { error } = useMe();
  if (error instanceof ApiError && error.status === 403 && (error.body as { detail?: string } | null)?.detail === "signups_closed")
    return <SignupsClosedScreen onSignOut={() => void endSession("/sign-in")} />;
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
    <>
      <Routes>
        <Route path="/sign-in/*" element={OFFLINE_BOOT ? <OfflineNotice /> : <SignInPage />} />
        <Route path="/sign-up/*" element={OFFLINE_BOOT ? <OfflineNotice /> : <SignUpPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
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
          <Route path="/notifications" element={<Notifications />} />
          <Route path="/welcome" element={<Welcome />} />
          <Route path="/account/security/*" element={<AccountSecurity />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <Toaster richColors />
      <TermsDialogHost />
    </>
  );
}
