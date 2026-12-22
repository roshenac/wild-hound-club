import { useEffect, useState } from "react";
import { MembershipPerks } from "@/components/MembershipPerks";
import { AdminFreeButton } from "@/components/AdminShortcut";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { ArrowLeft, Download, KeyRound, LogOut, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PageHeader, Panel } from "@/components/ui-kit";
import { ApiError, apiBlob, apiGet, apiPatch, apiPost, errorMessage } from "@/lib/api";
import { OFFLINE_BOOT } from "@/lib/offline";
import { gbp, useConfig, useMe } from "@/lib/hooks";
import { openBillingPortal, startCheckout } from "@/lib/payments";
import { endSession } from "@/lib/session";
import type { Profile, ProfileUpdate } from "@/lib/types";
import { MY_PHOTO_KEY, MyAvatar } from "@/components/MyAvatar";
import { compress } from "@/lib/image";
import { apiDelete, apiUpload } from "@/lib/api";

function ProfilePhotoPanel() {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const done = async (p: Profile) => {
    qc.setQueryData(["me"], p);
    await qc.invalidateQueries({ queryKey: ["me"] });
    await qc.invalidateQueries({ queryKey: MY_PHOTO_KEY });
  };
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.append("file", await compress(file), "photo.jpg");
      return apiUpload<Profile>("/me/photo", form);
    },
    onSuccess: async (p) => { await done(p); toast.success("Profile photo updated"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: () => apiDelete<Profile>("/me/photo"),
    onSuccess: async (p) => { await done(p); toast.success("Profile photo removed"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Panel title="Profile photo" testId="account-photo-panel">
      <div className="flex flex-wrap items-center gap-4">
        <MyAvatar className="size-20 text-xl" />
        <div className="grid gap-2">
          <p className="text-sm text-sage">Shown in the top-right corner instead of your initials.</p>
          <div className="flex flex-wrap gap-2">
            <label className={buttonVariants({ size: "sm", className: "cursor-pointer" })} data-testid="account-photo-upload-label">
              {upload.isPending ? "Uploading…" : me?.has_photo ? "Change photo" : "Add photo"}
              <input type="file" accept="image/*" className="sr-only" disabled={upload.isPending} data-testid="account-photo-input"
                onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) upload.mutate(f); }} />
            </label>
            {me?.has_photo && (
              <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate()} data-testid="account-photo-remove-button">Remove</Button>
            )}
          </div>
        </div>
      </div>
    </Panel>
  );
}

const STATUS: Record<Profile["membership_status"], string> = {
  none: "Not active",
  active: "Active",
  past_due: "Payment overdue",
  cancelled: "Cancelled",
  expired: "Expired",
};

export default function Account() {
  const { data: me } = useMe();
  const { data: cfg } = useConfig();
  const qc = useQueryClient();
  const [form, setForm] = useState<ProfileUpdate>({ first_name: "", last_name: "", phone: "", country: "" });
  const [loadedFor, setLoadedFor] = useState<string | null>(null);

  // Fill the form once per account; background refetches never overwrite what's being typed.
  useEffect(() => {
    if (me && loadedFor !== me.user_id) {
      setForm({ first_name: me.first_name, last_name: me.last_name, phone: me.phone, country: me.country });
      setLoadedFor(me.user_id);
    }
  }, [me, loadedFor]);
  const dirty = !!me && (["first_name", "last_name", "phone", "country"] as const).some((k) => form[k].trim() !== (me[k] ?? ""));

  const save = useMutation({
    mutationFn: () => apiPatch<Profile>("/me", form),
    onSuccess: (p) => {
      qc.setQueryData(["me"], p);
      setForm({ first_name: p.first_name, last_name: p.last_name, phone: p.phone, country: p.country });
      toast.success("Your details have been saved");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const exportData = useMutation({
    // ZIP with data + photos; the plain JSON file where the server has no ZIP (rollback to the old API)
    mutationFn: async (): Promise<{ blob: Blob; name: string }> => {
      try {
        return { blob: await apiBlob("/me/export/archive"), name: "wild-hound-club-my-data.zip" };
      } catch (e) {
        if (!(e instanceof ApiError) || e.status !== 404) throw e;
        const data = await apiGet<unknown>("/me/export");
        return { blob: new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }), name: "wild-hound-club-my-data.json" };
      }
    },
    onSuccess: ({ blob, name }) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      a.click();
      URL.revokeObjectURL(url);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const field = (key: keyof ProfileUpdate, label: string, type = "text") => (
    <div className="grid gap-1.5">
      <Label htmlFor={`acc-${key}`}>{label}</Label>
      <Input
        id={`acc-${key}`}
        type={type}
        value={form[key]}
        maxLength={60}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        data-testid={`account-${key.replace("_", "-")}-input`}
      />
    </div>
  );

  return (
    <div>
      <PageHeader title="My Account" />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <ProfilePhotoPanel />
        <Panel title="Personal details" testId="account-details-panel">
          <form
            className="grid gap-4 sm:grid-cols-2"
            onSubmit={(e) => {
              e.preventDefault();
              save.mutate();
            }}
          >
            {field("first_name", "First name")}
            {field("last_name", "Last name")}
            <div className="grid gap-1.5 sm:col-span-2">
              <Label>Email</Label>
              <Input value={me?.email ?? ""} disabled data-testid="account-email-value" />
            </div>
            {field("phone", "Phone", "tel")}
            {field("country", "Country")}
            <div className="sticky bottom-24 z-10 flex items-center gap-3 rounded-xl bg-white/95 py-2 sm:col-span-2 lg:static lg:bg-transparent">
              <Button type="submit" disabled={save.isPending || !me || !dirty} data-testid="account-save-button">
                {save.isPending ? "Saving…" : "Save details"}
              </Button>
              <span className="text-xs text-sage" data-testid="account-save-state">
                {dirty ? "You have unsaved changes" : "All changes saved"}
              </span>
            </div>
          </form>
        </Panel>

        <div className="grid content-start gap-5">
          <Panel title="Membership" testId="account-membership-panel">
            <div className="flex items-center justify-between">
              <span className="text-sm text-sage">Status</span>
              <span className="rounded-full bg-cream px-3 py-1 text-xs font-semibold text-forest" data-testid="account-membership-status">
                {me ? STATUS[me.membership_status] : "—"}
              </span>
            </div>
            {me?.membership_renews_at && (
              <p className="mt-2 text-sm text-sage" data-testid="account-membership-renews">
                {me.membership_cancels_at_period_end ? "Ends" : "Renews"} {format(new Date(me.membership_renews_at), "dd/MM/yyyy")}
              </p>
            )}
            <p className="mt-3 text-sm text-sage">Membership is {gbp(cfg?.membership_price_gbp)}/month and includes:</p>
            <MembershipPerks className="mt-2" compact={me?.membership_status === "active"} />
            <MembershipActions status={me?.membership_status} />
          </Panel>

          <Panel title="Security & privacy" testId="account-security-panel">
            <div className="grid gap-2">
              <Link to="/account/security" className={buttonVariants({ variant: "outline" })} data-testid="account-security-link">
                <KeyRound className="size-4" /> Password
              </Link>
              <Button variant="outline" onClick={() => exportData.mutate()} disabled={exportData.isPending} data-testid="account-export-button">
                <Download className="size-4" /> Download my data
              </Button>
              <Button variant="ghost" onClick={() => void endSession("/sign-in")} data-testid="account-sign-out-button">
                <LogOut className="size-4" /> Sign out
              </Button>
            </div>
          </Panel>

          <DeleteAccount />
        </div>
      </div>
    </div>
  );
}

function DeleteAccount() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const del = useMutation({
    mutationFn: () => apiPost<Profile>("/me/delete-request", { confirm: true }),
    onSuccess: (p) => {
      setOpen(false);
      qc.setQueryData(["me"], p);
      toast.success("Your account is scheduled for deletion");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Panel title="Delete account" testId="account-delete-panel">
      <p className="text-sm text-sage">
        Your account is hidden straight away and removed permanently after 30 days, with your dogs, progress, practice logs and rewards. You can restore it any time before then.
      </p>
      <Button variant="outline" className="mt-3 border-destructive/40 text-destructive hover:bg-destructive/5" onClick={() => { setTyped(""); setOpen(true); }} data-testid="account-delete-button">
        <Trash2 className="size-4" /> Delete my account
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent data-testid="account-delete-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading text-xl text-forest">Delete your account?</DialogTitle>
            <DialogDescription>
              Everything is removed for good 30 days from today. Download your data first if you'd like a copy. Type <b>DELETE</b> to confirm.
            </DialogDescription>
          </DialogHeader>
          <Input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="DELETE" aria-label="Type DELETE to confirm" data-testid="account-delete-confirm-input" />
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)} data-testid="account-delete-cancel-button">Keep my account</Button>
            <Button variant="destructive" disabled={typed.trim() !== "DELETE" || del.isPending} onClick={() => del.mutate()} data-testid="account-delete-confirm-button">
              {del.isPending ? "Deleting…" : "Delete account"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  );
}

export function AccountSecurity() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const change = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setMessage(""); setError("");
    try { await apiPost("/auth/password/change", { current_password: current, new_password: next }); setCurrent(""); setNext(""); setMessage("Password updated."); }
    catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  };
  if (OFFLINE_BOOT) return <p className="p-6 text-sage" data-testid="security-offline">Connect to the internet to manage your password and sessions.</p>;
  return (
    <div>
      <Link to="/account" className="mb-4 inline-flex items-center gap-1.5 text-sm text-sage hover:text-forest" data-testid="security-back-link">
        <ArrowLeft className="size-4" /> My account
      </Link>
      <div className="mx-auto w-full max-w-lg rounded-2xl border border-sand bg-white p-6" data-testid="security-user-profile">
        <h1 className="font-heading text-xl text-forest">Change password</h1>
        <form className="mt-4 grid gap-4" onSubmit={change}>
          <div className="grid gap-1.5"><Label htmlFor="current-password">Current password</Label><Input id="current-password" type="password" autoComplete="current-password" value={current} onChange={e => setCurrent(e.target.value)} required /></div>
          <div className="grid gap-1.5"><Label htmlFor="next-password">New password</Label><Input id="next-password" type="password" autoComplete="new-password" minLength={10} value={next} onChange={e => setNext(e.target.value)} required /></div>
          {error && <p className="text-sm text-destructive" role="alert">{error}</p>}{message && <p className="text-sm text-forest">{message}</p>}
          <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Update password"}</Button>
        </form>
      </div>
    </div>
  );
}

function MembershipActions({ status }: { status: Profile["membership_status"] | undefined }) {
  const qc = useQueryClient();
  const join = useMutation({ mutationFn: (admin_free: boolean) => startCheckout({ kind: "membership", admin_free }), onError: (e) => toast.error(errorMessage(e)) });
  const end = useMutation({
    mutationFn: () => apiPost<void>("/admin/shortcuts/end-membership"),
    onSuccess: async () => { await qc.invalidateQueries(); toast.success("Membership switched off (admin shortcut)"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const manage = useMutation({ mutationFn: openBillingPortal, onError: (e) => toast.error(errorMessage(e)) });
  if (!status) return null;
  if (status === "active" || status === "past_due")
    return (
      <div className="mt-3 grid gap-2">
        {status === "past_due" && <p className="text-sm text-brick">Your last payment didn't go through. Update your card to keep your membership.</p>}
        <Button variant="outline" disabled={manage.isPending} onClick={() => manage.mutate()} data-testid="account-manage-membership-button">
          {manage.isPending ? "Opening…" : "Manage or cancel membership"}
        </Button>
        <AdminFreeButton label="switch membership off" pending={end.isPending} onClick={() => end.mutate()} testId="account-admin-end-membership" className="w-fit" />
      </div>
    );
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      <Button disabled={join.isPending} onClick={() => join.mutate(false)} data-testid="account-join-membership-button">
        {join.isPending && !join.variables ? "Opening secure checkout…" : "Become a member"}
      </Button>
      <AdminFreeButton label="activate free" pending={join.isPending && join.variables} onClick={() => join.mutate(true)} testId="account-admin-free-membership" />
    </div>
  );
}
