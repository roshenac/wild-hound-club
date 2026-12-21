import { Navigate, Route, Routes } from "react-router-dom";
import { Show } from "@clerk/react";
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
import { SignInPage, SignUpPage } from "@/pages/AuthPages";
import Connect, { ComingNext } from "@/pages/Connect";
import PodDetail from "@/pages/PodDetail";
import Passport from "@/pages/Passport";
import Shop, { MyOrders } from "@/pages/Shop";
import { PaymentCancel, PaymentSuccess } from "@/pages/Payment";

function Protected({ children }: { children: React.ReactNode }) {
  if (OFFLINE_BOOT) return <ActiveDogProvider>{children}</ActiveDogProvider>;
  return (
    <>
      <Show when="signed-in">
        <ActiveDogProvider>{children}</ActiveDogProvider>
      </Show>
      <Show when="signed-out">
        <Navigate to="/sign-in" replace />
      </Show>
    </>
  );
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
          <Route
            path="/connect/pack"
            element={
              <ComingNext
                title="Find Your Pack"
                intro="Get matched each month with 3–5 nearby owners whose dogs are a good fit for yours."
                points={[
                  "Owner and dog profiles with privacy controls for behaviour details",
                  "Monthly matching drafted on the 1st, reviewed and approved by admins before anyone is notified",
                  "Matching on distance, availability, interests and dog compatibility, with dog safety first",
                  "Pack chat, suggested activities and I'm in / Maybe / Can't make it replies",
                ]}
              />
            }
          />
          <Route
            path="/explore"
            element={
              <ComingNext
                title="Adventures"
                intro="Discover and organise dog-friendly activities: hill walks, woodland, beaches, mantrailing and more."
                points={[
                  "Activity listings with map, terrain, difficulty, duration and dog suitability",
                  "Member-hosted activities and invitations",
                  "Carefully managed sessions for reactive and nervous dogs",
                ]}
              />
            }
          />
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
    </ClerkAuthProvider>
  );
}
