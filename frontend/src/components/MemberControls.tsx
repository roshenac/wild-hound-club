import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiPost, errorMessage } from "@/lib/api";
import type { MemberRow } from "@/lib/types";

export const accessLabel = {
  active: "Active",
  suspend_pending: "Blocked locally · sync pending",
  suspended: "Suspended",
  cleanup: "Cleanup pending",
};

type Action = "suspend" | "reinstate" | "reset" | "delete";

export function MemberControls({ member, onDeleted }: { member: MemberRow; onDeleted: () => void }) {
  const [choice, choose] = useState<Action | null>(null);
  const [text, setText] = useState("");
  const qc = useQueryClient();
  const state = member.access_state;
  const pending = state === "suspend_pending";
  const labels = {
    suspend: pending ? "Retry suspension" : "Suspend",
    reinstate: pending ? "Lift local block" : "Reinstate",
    reset: "Send password reset",
    delete: state === "cleanup" ? "Retry cleanup" : "Delete permanently",
  };
  const details = {
    suspend: "Block Wild Hound access and disable the linked Authentik account. Billing continues.",
    reinstate: pending ? "Allow access in Wild Hound only. Authentik will stay unchanged." : "Restore access in both Wild Hound and Authentik.",
    reset: "Ask Authentik to email a password reset link to " + member.email + ".",
    delete: (state === "cleanup" ? "Authentik account already deleted. " : "Permanently delete the Authentik account. ") +
      "Erase this member’s Wild Hound account, registration, dogs and files now. Financial records are retained. This cannot be undone.",
  };
  const actions: Action[] = state === "active" ? ["reset", "suspend"] : pending ? ["suspend", "reinstate"]
    : state === "suspended" ? ["reinstate", "delete"] : state === "cleanup" ? ["delete"] : [];
  const change = useMutation({
    mutationFn: (action: Action) => apiPost<void>(`/admin/members/${encodeURIComponent(member.user_id)}/manage`, {
      action, email: member.email, confirmation: action === "delete" ? text : "", reason: action === "suspend" ? text : "",
    }),
    onSuccess: (_, action) => {
      toast.success({ suspend: "Member suspended", reset: "Password reset requested", delete: "Member deleted",
        reinstate: pending ? "Local block lifted" : "Member reinstated" }[action]);
      if (action === "delete") {
        onDeleted();
        qc.removeQueries({ queryKey: ["admin-member-dogs", member.user_id] });
        void qc.invalidateQueries({ queryKey: ["admin-signups"] });
      }
    },
    onSettled: async () => {
      choose(null);
      setText("");
      await qc.invalidateQueries({ queryKey: ["admin-members"] });
    },
  });
  return (
    <section className="mx-4 grid gap-3 rounded-xl border border-tan bg-cream/40 p-4 text-sm text-forest">
      <h3 className="font-semibold">Account access · {accessLabel[state]}</h3>
      {member.role !== "member" || member.deletion_scheduled_for ? (
        <p>Administrators and accounts awaiting scheduled deletion are protected.</p>
      ) : choice && actions.includes(choice) ? (
        <>
          <p>{details[choice]}</p>
          {choice === "delete" && <label>Type DELETE to confirm
            <Input autoComplete="off" value={text} onChange={(e) => setText(e.target.value)} />
          </label>}
          {choice === "suspend" && <label>Reason (optional)
            <Input maxLength={200} value={text} onChange={(e) => setText(e.target.value)} />
          </label>}
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant={choice === "delete" ? "destructive" : "default"}
              disabled={change.isPending || (choice === "delete" && text !== "DELETE")} onClick={() => change.mutate(choice)}>
              {change.isPending ? "Working…" : labels[choice]}
            </Button>
            <Button size="sm" variant="outline" disabled={change.isPending} onClick={() => choose(null)}>Cancel</Button>
          </div>
        </>
      ) : (
        <div className="flex flex-wrap gap-2">
          {actions.map((a) => <Button key={a} disabled={change.isPending} size="sm" variant="outline"
            className={a === "delete" ? "text-brick" : ""} onClick={() => { change.reset(); setText(""); choose(a); }}>{labels[a]}</Button>)}
        </div>
      )}
      {change.isError && <p role="alert" className="text-brick">{errorMessage(change.error)}</p>}
    </section>
  );
}
