import { QueryClient } from "@tanstack/react-query";

// Exported so lib/session can wipe it at session boundaries — cached data outlives logout.
// offlineFirst: with no signal, queries still ask once so the service worker can answer from its cache.
export const queryClient = new QueryClient({ defaultOptions: { queries: { networkMode: "offlineFirst" } } });
