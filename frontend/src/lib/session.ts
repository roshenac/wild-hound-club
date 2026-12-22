// Keep one signed-in account's cached data from appearing in another account's session.
import { queryClient } from "./queryClient";
import { apiPost } from "./api";
import { clearOfflineData, markSignedIn, OFFLINE_BOOT } from "./offline";

export function beginSession(): void {
  queryClient.clear();
  markSignedIn(true);
  void clearOfflineData();
}

export async function endSession(redirectTo = "/sign-in"): Promise<void> {
  markSignedIn(false);
  await clearOfflineData();
  queryClient.clear();
  if (!OFFLINE_BOOT) {
    try { await apiPost("/auth/session"); } catch { /* local caches still clear if the server is offline */ }
  }
  window.location.assign(redirectTo);
}
