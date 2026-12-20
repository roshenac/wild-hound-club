// Offline support: boot without network, queue practice logs, sync once back online.
import { useSyncExternalStore } from "react";
import { ApiError, apiPost } from "@/lib/api";
import type { PracticeLogIn, TrainingLog } from "@/lib/types";

const SIGNED_IN = "whc.signedIn";
const QUEUE = "whc.pendingLogs";
const QUEUE_EVENT = "whc-queue";
export const API_CACHE = "whc-api-v1";

/** True when the app opened with no signal for someone who was signed in on this device. */
export const OFFLINE_BOOT = typeof navigator !== "undefined" && !navigator.onLine && localStorage.getItem(SIGNED_IN) === "1";

export function markSignedIn(on: boolean): void {
  if (on) localStorage.setItem(SIGNED_IN, "1");
  else localStorage.removeItem(SIGNED_IN);
}

export async function clearOfflineData(): Promise<void> {
  localStorage.removeItem(QUEUE);
  window.dispatchEvent(new Event(QUEUE_EVENT));
  if ("caches" in window) await caches.delete(API_CACHE).catch(() => undefined);
}

export function registerServiceWorker(): void {
  if (!("serviceWorker" in navigator)) return;
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => undefined);
  });
  if (OFFLINE_BOOT) {
    // Opened without signal: reload once the connection is back so sign-in can refresh.
    window.addEventListener("online", () => window.location.reload(), { once: true });
  }
}

export const isNetworkError = (e: unknown): boolean => !navigator.onLine || e instanceof TypeError;

// ---- online status ----
const subscribeOnline = (cb: () => void) => {
  window.addEventListener("online", cb);
  window.addEventListener("offline", cb);
  return () => {
    window.removeEventListener("online", cb);
    window.removeEventListener("offline", cb);
  };
};
export const useOnline = () => useSyncExternalStore(subscribeOnline, () => navigator.onLine);

// ---- practice-log queue ----
export interface PendingLog extends PracticeLogIn {
  local_id: string;
  queued_at: string;
}

let cachedRaw: string | null = null;
let cachedList: PendingLog[] = [];
export function pendingLogs(): PendingLog[] {
  const raw = localStorage.getItem(QUEUE);
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    try {
      cachedList = raw ? (JSON.parse(raw) as PendingLog[]) : [];
    } catch {
      cachedList = [];
    }
  }
  return cachedList;
}

function writeQueue(list: PendingLog[]): void {
  if (list.length) localStorage.setItem(QUEUE, JSON.stringify(list));
  else localStorage.removeItem(QUEUE);
  window.dispatchEvent(new Event(QUEUE_EVENT));
}

export function queueLog(log: PracticeLogIn): void {
  writeQueue([...pendingLogs(), { ...log, local_id: crypto.randomUUID(), queued_at: new Date().toISOString() }]);
}

const subscribeQueue = (cb: () => void) => {
  window.addEventListener(QUEUE_EVENT, cb);
  window.addEventListener("storage", cb);
  return () => {
    window.removeEventListener(QUEUE_EVENT, cb);
    window.removeEventListener("storage", cb);
  };
};
export const usePendingLogs = () => useSyncExternalStore(subscribeQueue, pendingLogs);

let syncing = false;
/** Sends queued logs. Returns how many were saved and how many the server refused. */
export async function syncPendingLogs(): Promise<{ synced: number; rejected: number }> {
  const result = { synced: 0, rejected: 0 };
  if (syncing || !navigator.onLine) return result;
  syncing = true;
  try {
    for (const item of pendingLogs()) {
      const { local_id, queued_at: _q, ...body } = item;
      try {
        await apiPost<TrainingLog>("/training-logs", body);
        result.synced += 1;
      } catch (e) {
        // Keep it for later on network/auth/server trouble; drop it only if the server refuses the log itself.
        if (!(e instanceof ApiError) || e.status === 401 || e.status === 429 || e.status >= 500) break;
        result.rejected += 1;
      }
      writeQueue(pendingLogs().filter((p) => p.local_id !== local_id));
    }
  } finally {
    syncing = false;
  }
  return result;
}
