import { useEffect, useLayoutEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ClerkProvider, useAuth } from "@clerk/react";
import { beginSession, configureAuthSession } from "@/lib/session";
import { markSignedIn, OFFLINE_BOOT } from "@/lib/offline";
import { hideSplash } from "@/lib/splash";

const appearance = {
  variables: {
    colorPrimary: "#1D3525",
    colorPrimaryForeground: "#ffffff",
    colorBackground: "#ffffff",
    colorForeground: "#1D3525",
    colorInput: "#ffffff",
    colorInputForeground: "#1D3525",
    colorBorder: "#D9CEB4",
    fontFamily: "'Instrument Sans Variable', system-ui, sans-serif",
    borderRadius: "10px",
  },
};

interface ClerkCfg {
  enabled: boolean;
  publishable_key: string;
  proxy_url: string;
}

// Starts Clerk from the backend's runtime config, so live keys need no rebuild.
export default function ClerkAuthProvider({ children }: { children: React.ReactNode }) {
  // Opened with no signal: show the last saved data; Clerk starts after the page reloads online.
  if (OFFLINE_BOOT) {
    hideSplash();
    return <>{children}</>;
  }
  return <OnlineClerk>{children}</OnlineClerk>;
}

function OnlineClerk({ children }: { children: React.ReactNode }) {
  const navigate = useNavigate();
  const [config, setConfig] = useState<ClerkCfg | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async (attempt = 0): Promise<void> => {
      try {
        const cfg = (await (await fetch(`/api/clerk/config`)).json()) as ClerkCfg;
        if (cfg.enabled) {
          if (!cancelled) setConfig(cfg);
          return;
        }
      } catch {
        /* retry below */
      }
      if (cancelled) return;
      if (attempt >= 20) {
        hideSplash();
        setUnavailable(true);
        return;
      }
      setTimeout(() => void load(attempt + 1), 1500);
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  if (unavailable)
    return (
      <p className="p-6 text-sage" data-testid="auth-unavailable">
        Sign-in is unavailable right now. Refresh the page to try again.
      </p>
    );
  if (!config) return null;
  return (
    <ClerkProvider
      publishableKey={config.publishable_key}
      proxyUrl={config.proxy_url || undefined}
      appearance={appearance}
      routerPush={(to) => navigate(to)}
      routerReplace={(to) => navigate(to, { replace: true })}
      signInUrl="/sign-in"
      signUpUrl="/sign-up"
      signInFallbackRedirectUrl="/"
      signUpFallbackRedirectUrl="/"
      afterSignOutUrl="/sign-in"
    >
      <AuthBridge>{children}</AuthBridge>
    </ClerkProvider>
  );
}

function AuthBridge({ children }: { children: React.ReactNode }) {
  const { isLoaded, sessionId, getToken, signOut } = useAuth();
  const [readySession, setReadySession] = useState<typeof sessionId>();
  useLayoutEffect(() => {
    if (!isLoaded) return;
    hideSplash();
    markSignedIn(!!sessionId);
    configureAuthSession({ getToken, signOut: (redirectUrl) => signOut({ redirectUrl }) });
    if (readySession === sessionId) return;
    if (readySession !== undefined) beginSession();
    setReadySession(sessionId);
  }, [isLoaded, sessionId, readySession, getToken, signOut]);
  return isLoaded && sessionId !== undefined && readySession === sessionId ? children : null;
}
