import { Navigate, Route, Routes } from "react-router-dom";
import { Show } from "@clerk/react";
import ClerkAuthProvider from "@/components/auth/ClerkAuthProvider";
import AppShell from "@/components/AppShell";
import { Toaster } from "@/components/ui/sonner";
import { ActiveDogProvider } from "@/lib/hooks";
import Home from "@/pages/Home";
import Skills from "@/pages/Skills";
import SkillDetail from "@/pages/SkillDetail";
import Rewards from "@/pages/Rewards";
import { Booking, Logged } from "@/pages/BookingLogged";
import About from "@/pages/About";
import Dogs from "@/pages/Dogs";
import Account, { AccountSecurity } from "@/pages/Account";
import Admin from "@/pages/Admin";
import { SignInPage, SignUpPage } from "@/pages/AuthPages";

function Protected({ children }: { children: React.ReactNode }) {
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

export default function App() {
  return (
    <ClerkAuthProvider>
      <Routes>
        <Route path="/sign-in/*" element={<SignInPage />} />
        <Route path="/sign-up/*" element={<SignUpPage />} />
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
