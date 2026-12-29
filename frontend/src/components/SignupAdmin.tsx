import { accountError } from "@/components/DataDownload";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { BellRing, Check, Copy, Download, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { EmptyState, Panel } from "@/components/ui-kit";
import { WaitlistMap } from "@/components/WaitlistMap";
import { ApiError, apiDelete, apiGet, apiPost, apiPut, errorMessage } from "@/lib/api";
import type { RegistrationRequest, SignupAdmin as SignupAdminData, SignupStatus } from "@/lib/types";

function applicationServerKey(value: string): ArrayBuffer {
  const padding = "=".repeat((4 - (value.length % 4)) % 4);
  const binary = atob((value + padding).replace(/-/g, "+").replace(/_/g, "/"));
  const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
  return bytes.buffer as ArrayBuffer;
}

/** Admin: open/close new sign-ups and view the interest waiting list. */
export function SignupAdmin() {
  const qc = useQueryClient();
  const { data, isError } = useQuery({ queryKey: ["admin-signups"], queryFn: () => apiGet<SignupAdminData>("/admin/signups") });
  const refresh = async () => { await qc.invalidateQueries({ queryKey: ["admin-signups"] }); await qc.invalidateQueries({ queryKey: ["signup-status"] }); };
  const toggle = useMutation({
    mutationFn: (open: boolean) => apiPut<SignupStatus>("/admin/signups", { open }),
    onSuccess: async (s) => { await refresh(); toast.success(s.open ? "Sign-ups are open" : "Sign-ups closed — new visitors see the waiting list"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: (id: string) => apiDelete(`/admin/waitlist/${id}`),
    onSuccess: async () => { await refresh(); await qc.invalidateQueries({ queryKey: ["admin-waitlist-map"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const [check, setCheck] = useState<{ id: string; name: string; confirmation: string } | null>(null);
  const [pushEnabled, setPushEnabled] = useState(false);
  const [pushBusy, setPushBusy] = useState(false);
  const { data: pushStatus, refetch: refreshPushStatus } = useQuery({
    queryKey: ["admin-push-status"],
    queryFn: () => apiGet<{ configured: boolean; subscribed: boolean }>("/admin/push/status"),
  });
  const testPush = useMutation({
    mutationFn: () => apiPost<{ sent: boolean }>("/admin/push/test"),
    onSuccess: () => toast.success("Test alert sent to this phone"),
    onError: (e) => toast.error(errorMessage(e)),
  });
  useEffect(() => { if (pushStatus) setPushEnabled(pushStatus.subscribed); }, [pushStatus]);
  const togglePhoneAlerts = async () => {
    setPushBusy(true);
    let createdSubscription: PushSubscription | null = null;
    try {
      if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
        throw new Error("Phone notifications are not supported by this browser.");
      }
      const registration = await navigator.serviceWorker.ready;
      const current = await registration.pushManager.getSubscription();
      if (pushEnabled) {
        if (current) {
          await apiPost<void>("/admin/push/unsubscribe", { endpoint: current.endpoint, keys: current.toJSON().keys });
          await current.unsubscribe();
        }
        setPushEnabled(false);
        toast.success("Phone notifications turned off on this device");
        return;
      }
      if (!pushStatus?.configured) throw new Error("Phone alerts need the Web Push keys added to the Wild Hound server first.");
      if (/iPhone|iPad|iPod/i.test(navigator.userAgent)
        && !window.matchMedia("(display-mode: standalone)").matches
        && (navigator as Navigator & { standalone?: boolean }).standalone !== true) {
        throw new Error("On iPhone, open Wild Hound from its Home Screen icon to enable notifications.");
      }
      const permission = await Notification.requestPermission();
      if (permission !== "granted") throw new Error("Allow notifications for Wild Hound in your device settings, then try again.");
      const { public_key } = await apiGet<{ public_key: string }>("/admin/push/public-key");
      const subscription = current ?? await registration.pushManager.subscribe({
        userVisibleOnly: true, applicationServerKey: applicationServerKey(public_key),
      });
      if (!current) createdSubscription = subscription;
      const json = subscription.toJSON();
      if (!json.keys?.p256dh || !json.keys.auth) throw new Error("This device did not provide the notification keys.");
      await apiPost<void>("/admin/push/subscribe", { endpoint: subscription.endpoint, keys: json.keys });
      setPushEnabled(true);
      await refreshPushStatus();
      toast.success("Phone alerts enabled for new registration requests");
    } catch (error) {
      if (createdSubscription) await createdSubscription.unsubscribe().catch(() => undefined);
      toast.error(errorMessage(error));
    } finally {
      setPushBusy(false);
    }
  };
  const reviewError = async (error: unknown, id: string) => {
    const detail = error instanceof ApiError
      ? (error.body as { detail?: { code?: string; name: string; confirmation: string } } | null)?.detail
      : undefined;
    if (detail?.code === "check_invitation") {
      setCheck({ id, name: detail.name, confirmation: detail.confirmation });
      return;
    }
    await refresh();
    accountError(error);
  };
  const clearMissing = useMutation({
    mutationFn: ({ id, confirmation }: { id: string; confirmation: string }) =>
      apiPost<void>(`/admin/registration-requests/${id}/confirm-missing`, { confirmation, confirmed_missing: true }),
    onSuccess: async () => {
      setCheck(null);
      await refresh();
      toast.success("Old invitation reference cleared. You can now resend or delete the request.");
    },
    onError: async (e) => { setCheck(null); await refresh(); accountError(e); },
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approve" | "deny" }) =>
      apiPost<RegistrationRequest>(`/admin/registration-requests/${id}/${decision}`),
    onSuccess: async (request) => {
      await refresh();
      await qc.invalidateQueries({ queryKey: ["admin-members"] });
      toast.success(request.status === "approved" ? "Request approved" : "Request denied");
    },
    onError: (error, { id }) => reviewError(error, id),
  });
  const deleteRequest = useMutation({
    mutationFn: (id: string) => apiDelete<void>(`/admin/registration-requests/${id}`),
    onSuccess: async () => { await refresh(); toast.success("Registration request deleted"); },
    onError: reviewError,
  });
  const reviewing = decide.isPending || deleteRequest.isPending || clearMissing.isPending;
  const list = data?.waitlist ?? [];
  const requests = data?.registration_requests ?? [];
  const pendingRequests = requests.filter((r) => r.status === "pending");
  const csv = () => {
    const q = (v: string) => `"${v.replace(/"/g, '""')}"`;
    const rows = [["Name", "Email", "Postcode", "Dogs", "Interests", "Joined", "Has account"],
      ...list.map((w) => [w.name, w.email, w.postcode, w.dogs, w.interests, format(new Date(w.created_at), "yyyy-MM-dd"), w.has_account ? "yes" : "no"])];
    const url = URL.createObjectURL(new Blob([rows.map((r) => r.map(q).join(",")).join("\n")], { type: "text/csv" }));
    const a = document.createElement("a"); a.href = url; a.download = "wild-hound-waiting-list.csv"; a.click(); URL.revokeObjectURL(url);
  };
  return (
    <Panel testId="admin-signups-panel">
      <div className="flex flex-wrap items-start gap-4">
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-semibold text-forest">New sign-ups</h2>
          <p className="text-sm text-sage" data-testid="admin-signups-state">
            {data ? (data.open ? "Open — registration requests go to admins for review." : `Closed${data.closed_since ? ` since ${format(new Date(data.closed_since), "d MMM yyyy")}` : ""} — new visitors see the waiting list. Existing members and admins can still sign in.`) : "Loading…"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${data?.open ? "bg-[#2E7D32] text-white" : "bg-brick text-white"}`} data-testid="admin-signups-badge">
            {data ? (data.open ? "OPEN" : "CLOSED") : "…"}
          </span>
          <Button size="sm" variant={data?.open ? "outline" : "default"} disabled={!data || toggle.isPending}
            onClick={() => data && (data.open ? window.confirm("Close new sign-ups? New visitors will see the waiting list instead.") : true) && toggle.mutate(!data.open)}
            data-testid="admin-signups-toggle">
            {toggle.isPending ? "Saving…" : data?.open ? "Close sign-ups" : "Open sign-ups"}
          </Button>
        </div>
      </div>
      <div className="mt-5">
        <h3 className="font-semibold text-forest" data-testid="admin-registration-request-count">
          Registration requests ({pendingRequests.length} pending)
        </h3>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" disabled={pushBusy} onClick={() => void togglePhoneAlerts()} data-testid="admin-registration-push-toggle">
            <BellRing className="size-3.5" /> {pushBusy ? "Updating…" : pushEnabled ? "Turn off phone alerts" : "Get phone alerts"}
          </Button>
          {pushEnabled && <Button size="sm" variant="outline" disabled={testPush.isPending} onClick={() => testPush.mutate()} data-testid="admin-registration-push-test">{testPush.isPending ? "Sending…" : "Send test alert"}</Button>}
          <span className="text-xs text-sage">Alerts are sent to this device when a new request arrives.</span>
        </div>
        {pushStatus?.configured === false && <p className="mt-1 text-xs text-brick">Phone alerts need Web Push keys configured in the Wild Hound server environment.</p>}
        <p className="mt-1 text-xs text-sage">Approval emails an Authentik enrollment link so the applicant can create their account and password. Denied requests are simply recorded.</p>
        {data && requests.length === 0 && <EmptyState testId="admin-registration-requests-empty">No registration requests yet.</EmptyState>}
        <ul className="mt-2 grid gap-2">
          {requests.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-tan p-3 text-sm" data-testid={`admin-registration-request-${r.id}`}>
              <div className="min-w-0 flex-1">
                <b className="text-forest">{[r.first_name, r.last_name].filter(Boolean).join(" ")}</b>
                <span className="text-sage"> · {r.email}</span>
                <p className="text-[11px] text-sage">Requested {format(new Date(r.created_at), "d MMM yyyy")}</p>
              </div>
              {r.status === "pending" ? <div className="flex gap-2">
                <Button size="sm" disabled={reviewing || check?.id === r.id} onClick={() => decide.mutate({ id: r.id, decision: "approve" })} data-testid={`admin-registration-approve-${r.id}`}>
                  <Check className="size-3.5" /> Approve
                </Button>
                <Button size="sm" variant="outline" disabled={reviewing || check?.id === r.id} onClick={() => decide.mutate({ id: r.id, decision: "deny" })} data-testid={`admin-registration-deny-${r.id}`}>
                  <X className="size-3.5" /> Deny
                </Button>
              </div> : <div className="flex items-center gap-2">
                <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${r.status === "approved" ? "bg-moss-soft text-forest" : "bg-cream text-sage"}`}>
                  {r.status === "approved" ? "Approved" : "Denied"}
                </span>
                {r.status === "approved" && <Button size="sm" variant="outline" disabled={reviewing || check?.id === r.id}
                  onClick={() => decide.mutate({ id: r.id, decision: "approve" })} data-testid={`admin-registration-resend-${r.id}`}>
                  Resend invitation
                </Button>}
              </div>}
              <Button size="sm" variant="ghost" className="text-red-800 hover:bg-red-50 hover:text-red-900"
                disabled={reviewing || check?.id === r.id} aria-label={`Delete registration request for ${r.email}`}
                data-testid={`admin-registration-delete-${r.id}`}
                onClick={() => {
                  const warning = "This permanently removes the request and cancels any linked invitation. Existing accounts are kept.";
                  if (window.confirm(`Delete the registration request for ${r.email}?\n\n${warning}`)) deleteRequest.mutate(r.id);
                }}>
                <Trash2 className="size-4" /> Delete
              </Button>
              {check?.id === r.id && (
                <div role="alert" className="w-full rounded-lg border border-tan bg-cream p-3 text-forest">
                  <p className="font-semibold">Check this invitation in Authentik</p>
                  <p className="mt-1">Authentik refused to cancel the previous link. Search Invitations for
                    {" "}<code className="break-all select-all">{check.name}</code>.</p>
                  <p className="mt-1">If it still exists, cancel it in Authentik first. Clearing the reference here cannot disable a live link.</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button size="sm" disabled={reviewing} onClick={() => clearMissing.mutate(check)}>
                      I verified the invitation is gone
                    </Button>
                    <Button size="sm" variant="outline" disabled={reviewing} onClick={() => setCheck(null)}>Cancel</Button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <h3 className="font-semibold text-forest" data-testid="admin-waitlist-count">Waiting list ({list.length})</h3>
        {list.length > 0 && (
          <div className="ml-auto flex gap-2">
            <Button size="sm" variant="outline" onClick={() => { void navigator.clipboard.writeText(list.map((w) => w.email).join(", ")); toast.success("Emails copied"); }} data-testid="admin-waitlist-copy">
              <Copy className="size-3.5" /> Copy emails
            </Button>
            <Button size="sm" variant="outline" onClick={csv} data-testid="admin-waitlist-csv"><Download className="size-3.5" /> Download CSV</Button>
          </div>
        )}
      </div>
      {list.length > 0 && <WaitlistMap />}
      {isError && <EmptyState>Couldn't load the waiting list.</EmptyState>}
      {data && list.length === 0 && <EmptyState testId="admin-waitlist-empty">Nobody on the waiting list yet.</EmptyState>}
      <ul className="mt-2 grid gap-2">
        {list.map((w) => (
          <li key={w.id} className="flex items-start gap-3 rounded-xl border border-tan p-3 text-sm" data-testid={`admin-waitlist-${w.id}`}>
            <div className="min-w-0 flex-1">
              <b className="text-forest">{w.name}</b> <span className="text-sage">· {w.email}{w.postcode ? ` · ${w.postcode}` : ""}</span>
              {w.has_account && <span className="ml-2 rounded-full bg-moss-soft px-2 py-0.5 text-[11px] font-semibold text-forest">Has an account</span>}
              {(w.dogs || w.interests) && <p className="mt-0.5 text-xs text-sage">{[w.dogs, w.interests].filter(Boolean).join(" — ")}</p>}
              <p className="text-[11px] text-sage">Joined {format(new Date(w.created_at), "d MMM yyyy")}</p>
            </div>
            <Button size="icon-sm" variant="ghost" aria-label={`Remove ${w.name}`} onClick={() => remove.mutate(w.id)} data-testid={`admin-waitlist-remove-${w.id}`}><Trash2 className="size-4" /></Button>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
