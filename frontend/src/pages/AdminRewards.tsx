import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { EmptyState, Panel } from "@/components/ui-kit";
import { apiGet, apiPatch, apiPut, errorMessage } from "@/lib/api";
import type { Claim, ClaimStatus, Milestone } from "@/lib/types";
import { ddmm } from "@/pages/Connect";

const STATUSES: ClaimStatus[] = ["requested", "processing", "dispatched", "fulfilled", "cancelled"];
const LABEL: Record<ClaimStatus, string> = { requested: "Requested", processing: "Processing", dispatched: "Dispatched", fulfilled: "Fulfilled", cancelled: "Cancelled" };

function MilestoneRow({ m }: { m: Milestone }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ title: m.title, threshold: m.threshold, reward: m.reward });
  const save = useMutation({
    mutationFn: () => apiPut(`/admin/milestones/${m.key}`, f),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["milestones"] });
      void qc.invalidateQueries({ queryKey: ["rewards"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
      toast.success("Milestone saved");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <li className="grid gap-2 rounded-xl border border-tan p-3 sm:grid-cols-[1fr_6rem_2fr_auto]" data-testid={`admin-milestone-${m.key}`}>
      <Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} aria-label="Title" data-testid={`admin-milestone-title-${m.key}`} />
      <Input
        type="number"
        disabled={m.kind !== "rank"}
        value={f.threshold ?? ""}
        placeholder="—"
        onChange={(e) => setF({ ...f, threshold: e.target.value ? Number(e.target.value) : null })}
        aria-label="Points threshold"
        data-testid={`admin-milestone-threshold-${m.key}`}
      />
      <Input value={f.reward} onChange={(e) => setF({ ...f, reward: e.target.value })} aria-label="Reward" data-testid={`admin-milestone-reward-${m.key}`} />
      <Button size="sm" variant="outline" disabled={save.isPending} onClick={() => save.mutate()} data-testid={`admin-milestone-save-${m.key}`}>
        Save
      </Button>
    </li>
  );
}

export function AdminRewards() {
  const qc = useQueryClient();
  const { data: claims } = useQuery({ queryKey: ["admin-claims"], queryFn: () => apiGet<Claim[]>("/admin/reward-claims") });
  const { data: milestones } = useQuery({ queryKey: ["milestones"], queryFn: () => apiGet<Milestone[]>("/milestones") });
  const update = useMutation({
    mutationFn: ({ id, status }: { id: string; status: ClaimStatus }) => apiPatch(`/admin/reward-claims/${id}`, { status, note: "" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["admin-claims"] });
      toast.success("Fulfilment status updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="grid gap-5">
      <Panel title="Reward claims & fulfilment" testId="admin-claims">
        {(claims ?? []).length === 0 && <EmptyState testId="admin-claims-empty">No reward claims yet.</EmptyState>}
        <ul className="grid gap-2">
          {claims?.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-tan p-3 text-sm" data-testid={`admin-claim-${c.id}`}>
              <div className="min-w-0 flex-1">
                <div className="font-medium text-forest">
                  {c.title} · {c.dog_name} <span className="font-normal text-sage">({c.owner_name}, {c.owner_email})</span>
                </div>
                <div className="text-xs text-sage">
                  {c.reward} · claimed {ddmm(c.created_at)}
                  {c.address && ` · ${c.address.name}, ${c.address.line1}${c.address.line2 ? `, ${c.address.line2}` : ""}, ${c.address.city} ${c.address.postcode}`}
                </div>
              </div>
              <Select value={c.status} onValueChange={(v: string) => update.mutate({ id: c.id, status: v as ClaimStatus })}>
                <SelectTrigger size="sm" className="w-36" data-testid={`admin-claim-status-${c.id}`}>
                  <SelectValue>{(v) => LABEL[v as ClaimStatus]}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {STATUSES.map((s) => (
                    <SelectItem key={s} value={s}>
                      {LABEL[s]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </li>
          ))}
        </ul>
      </Panel>
      <Panel title="Milestones & thresholds" testId="admin-milestones">
        <p className="mb-3 text-xs text-sage">Title · points needed (rank milestones only) · reward description.</p>
        <ul className="grid gap-2">{milestones?.map((m) => <MilestoneRow key={m.key} m={m} />)}</ul>
      </Panel>
    </div>
  );
}
