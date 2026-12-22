// Keep one signed-in account's cached data from appearing in another account's session.
import { apiGet } from "./api";
import { queryClient } from "./queryClient";
import { clearOfflineData, markSignedIn, OFFLINE_BOOT } from "./offline";

export const sessionKey = ["local-session"] as const;
type Session = { authenticated: boolean; user_id: string | null };

export async function loadSession(): Promise<Session> {
  const session = await apiGet<Session>("/auth/session");
  const previous = queryClient.getQueryData<Session>(sessionKey);
  if (session.authenticated && (!previous?.authenticated || previous.user_id !== session.user_id)) {
    // Finish cleanup before mounting the dashboard. Clearing after mount cancels
    // the first profile, notification and dog requests, including the session itself.
    queryClient.removeQueries({ predicate: query => query.queryKey[0] !== sessionKey[0] });
    queryClient.getMutationCache().clear();
    markSignedIn(true);
    await clearOfflineData();
  }
  return session;
}

export async function endSession(redirectTo = "/sign-in"): Promise<void> {
  markSignedIn(false);
  await clearOfflineData();
  queryClient.clear();
  if (!OFFLINE_BOOT) {
    window.location.assign("/api/auth/logout");
    return;
  }
  window.location.assign(redirectTo);
}
