import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { CloudOff, RefreshCw, Undo2, LogOut } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { DataDownload, VerificationNotice } from "@/components/DataDownload";
import { Panel } from "@/components/ui-kit";
import { apiPost, errorMessage } from "@/lib/api";
import { syncPendingLogs, useOnline, usePendingLogs } from "@/lib/offline";
import { endSession } from "@/lib/session";
import type { Profile } from "@/lib/types";

/** Offline banner + sends practice logs saved without signal as soon as the connection returns. */
export function OfflineSync() {
  const online = useOnline();
  const pending = usePendingLogs();
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);

  const sync = async (manual = false) => {
    setBusy(true);
    const { synced, rejected } = await syncPendingLogs();
    setBusy(false);
    if (synced) {
      await qc.invalidateQueries({ queryKey: ["training-logs"] });
      toast.success(`${synced} offline practice log${synced === 1 ? "" : "s"} synced`);
    }
    if (rejected) toast.error(`${rejected} offline log${rejected === 1 ? " was" : "s were"} refused (for example a dog that no longer exists).`);
    if (manual && !synced && !rejected) toast.error("Couldn't sync yet. We'll keep trying.");
  };

  useEffect(() => {
    if (online && pending.length) void sync();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [online, pending.length]);

  if (online && pending.length === 0) return null;
  return (
    <div
      className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-tan bg-cream/80 px-4 py-2.5 text-sm text-forest"
      role="status"
      data-testid="offline-banner"
    >
      <CloudOff className="size-4 shrink-0" aria-hidden />
      <span className="min-w-0 flex-1">
        {online ? "Back online." : "You're offline. Reconnect to load private details."}
        {pending.length > 0 && (
          <b data-testid="offline-pending-count">
            {" "}
            {pending.length} practice log{pending.length === 1 ? "" : "s"} waiting to sync.
          </b>
        )}
      </span>
      {online && pending.length > 0 && (
        <Button size="sm" variant="outline" disabled={busy} onClick={() => void sync(true)} data-testid="offline-sync-button">
          <RefreshCw className={busy ? "size-4 animate-spin" : "size-4"} /> Sync now
        </Button>
      )}
    </div>
  );
}

/** Shown instead of the app while the member's deletion request is in its 30-day grace period. */
export function DeletionPending({ me }: { me: Profile }) {
  const qc = useQueryClient();
  const restore = useMutation({
    mutationFn: () => apiPost<Profile>("/me/restore"),
    onSuccess: async (p) => {
      qc.setQueryData(["me"], p);
      await qc.invalidateQueries();
      toast.success("Welcome back — your account has been restored");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="mx-auto max-w-lg py-10" data-testid="deletion-pending-screen">
      <Panel title="Your account is scheduled for deletion">
        <p className="text-sm leading-relaxed text-sage">
          Your account is hidden. We plan to remove your profile, dogs and training records after{" "}
          <b className="text-forest" data-testid="deletion-date">
            {me.deletion_scheduled_for ? format(new Date(me.deletion_scheduled_for), "d MMMM yyyy") : "—"}
          </b>
          . You can restore your account before then. We keep some financial and security records as explained in the privacy policy.
        </p>
        <VerificationNotice />
        <div className="mt-4"><DataDownload /></div>
        <div className="mt-5 flex flex-wrap gap-2">
          <Button onClick={() => restore.mutate()} disabled={restore.isPending} data-testid="deletion-restore-button">
            <Undo2 className="size-4" /> {restore.isPending ? "Restoring…" : "Restore my account"}
          </Button>
          <Button variant="ghost" onClick={() => void endSession("/sign-in")} data-testid="deletion-sign-out-button">
            <LogOut className="size-4" /> Sign out
          </Button>
        </div>
        <p className="mt-4 text-xs text-sage">Training Pods you were in were left when you asked to delete. Restoring doesn't rejoin them.</p>
      </Panel>
    </div>
  );
}
