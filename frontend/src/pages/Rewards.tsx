import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { Mountain } from "lucide-react";
import { toast } from "sonner";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EmptyState, PageHeader, Panel, ProgressBar } from "@/components/ui-kit";
import { apiGet, apiPost, errorMessage } from "@/lib/api";
import { useActiveDog, useConfig, useMe, useOverview } from "@/lib/hooks";
import type { Address, ClaimStatus, LedgerRow, RewardState } from "@/lib/types";
import { cn } from "@/lib/utils";

const CLAIM_LABEL: Record<ClaimStatus, string> = {
  requested: "Claimed · awaiting dispatch",
  processing: "Being prepared",
  dispatched: "Dispatched",
  fulfilled: "Received",
  cancelled: "Cancelled",
};

function ClaimDialog({ dogId, reward, onClose }: { dogId: string; reward: RewardState; onClose: () => void }) {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const [a, setA] = useState<Address>({ name: [me?.first_name, me?.last_name].filter(Boolean).join(" "), line1: "", line2: "", city: "", postcode: "" });
  const claim = useMutation({
    mutationFn: () => apiPost<RewardState>(`/dogs/${dogId}/rewards/${reward.key}/claim`, { address: reward.physical ? a : null }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["rewards", dogId] });
      await qc.invalidateQueries({ queryKey: ["achievements", dogId] });
      toast.success(reward.physical ? `${reward.title} claimed. We'll post it soon!` : `${reward.title} unlocked!`);
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const field = (k: keyof Address, label: string) => (
    <div className="grid gap-1.5">
      <Label htmlFor={`addr-${k}`}>{label}</Label>
      <Input id={`addr-${k}`} value={a[k]} onChange={(e) => setA({ ...a, [k]: e.target.value })} data-testid={`claim-address-${k}`} />
    </div>
  );
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="claim-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">Claim {reward.title}</DialogTitle>
          <DialogDescription>{reward.reward}</DialogDescription>
        </DialogHeader>
        {reward.physical ? (
          <div className="grid gap-3">
            <p className="text-xs text-sage">Physical rewards are posted to UK addresses only.</p>
            {field("name", "Full name")}
            {field("line1", "Address line 1")}
            {field("line2", "Address line 2 (optional)")}
            <div className="grid grid-cols-2 gap-3">
              {field("city", "Town / city")}
              {field("postcode", "Postcode")}
            </div>
          </div>
        ) : (
          <p className="text-sm text-sage">This is a digital reward. It's added to your Adventure Passport straight away.</p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={claim.isPending} onClick={() => claim.mutate()} data-testid="claim-confirm-button">
            {claim.isPending ? "Claiming…" : "Claim reward"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function Rewards() {
  const { activeDog } = useActiveDog();
  const { data: ov } = useOverview(activeDog?.id);
  const { data: cfg } = useConfig();
  const [claiming, setClaiming] = useState<RewardState | null>(null);
  const { data: rewards, isError } = useQuery({
    queryKey: ["rewards", activeDog?.id],
    queryFn: () => apiGet<RewardState[]>(`/dogs/${activeDog!.id}/rewards`),
    enabled: !!activeDog,
  });
  const { data: history } = useQuery({
    queryKey: ["points-history", activeDog?.id],
    queryFn: () => apiGet<LedgerRow[]>(`/dogs/${activeDog!.id}/points-history`),
    enabled: !!activeDog,
  });
  const points = ov?.points ?? 0;
  const target = ov?.next_rank?.threshold ?? 75;
  const open = (rewards ?? []).filter((r) => r.eligible && !r.claim_status);

  return (
    <div>
      <PageHeader title="Points & Rewards" />
      <Panel className="border-[#CDBB8A]" testId="rewards-journey">
        <div className="text-[11px] font-semibold tracking-[0.1em] text-[#8C6A38] uppercase">Trail Reward Journey</div>
        <div className="mt-1 font-serif-num text-3xl text-forest sm:text-4xl" data-testid="rewards-points">
          {points} pts
        </div>
        <p className="text-xs text-sage">{ov?.next_rank ? `${ov.next_rank.points_to_go} pts to reach ${ov.next_rank.title}` : ov ? "Top rank reached" : "75 pts to reach Trail Dog Starter"}</p>
        <div className="mt-3 flex items-center gap-3 rounded-xl border border-[#CDBB8A] p-3">
          <span className="flex size-11 items-center justify-center rounded-full border-2 border-brick/70 bg-canvas">
            <Mountain className="size-5 text-forest" aria-hidden />
          </span>
          <div>
            <div className="font-heading font-semibold text-forest" data-testid="rewards-badge-title">
              {ov?.rank.title ?? "No Badge Yet"}
            </div>
            <div className="text-xs text-sage">{ov?.rank.title ? `You've reached ${ov.rank.title}.` : "Reach 75 points to unlock your first digital badge."}</div>
          </div>
        </div>
        <div className="mt-3 flex justify-between text-xs text-sage">
          <span>
            {points} / {target} pts
          </span>
          <span>{ov?.progress_pct ?? 0}%</span>
        </div>
        <div className="mt-1.5">
          <ProgressBar pct={ov?.progress_pct ?? 0} />
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link to="/booking" className={buttonVariants({ variant: "outline" })} data-testid="rewards-book-walk-link">
            Book Your Next Walk
          </Link>
          <Button variant="outline" disabled={open.length === 0} onClick={() => setClaiming(open[0])} data-testid="rewards-claim-all-button">
            Claim Open Rewards {open.length > 0 && `(${open.length})`}
          </Button>
        </div>
      </Panel>

      <Panel className="mt-5" title="Milestone Rewards" testId="rewards-milestones">
        <p className="text-sm text-sage">
          <b className="text-forest">Reward delivery:</b> {cfg?.reward_delivery_note}
        </p>
        {!activeDog && <EmptyState>Add a dog to start earning rewards.</EmptyState>}
        {isError && <EmptyState>Rewards couldn't load right now.</EmptyState>}
        <ol className="mt-4 grid gap-3 border-l-2 border-cream pl-4">
          {rewards?.map((m) => (
            <li key={m.key} className="relative" data-testid={`milestone-${m.key}`}>
              <span className={cn("absolute top-5 -left-[23px] size-3 rounded-full border-2 border-tan", m.eligible ? "bg-forest" : "bg-white")} />
              <div className={cn("flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-white p-3 transition-[box-shadow,border-color]", m.eligible ? "border-forest/40 shadow-sm" : "border-tan")}>
                <img src={`/badges/${m.key}.png`} alt="" loading="lazy" onError={(e) => { e.currentTarget.style.display = "none"; }}
                  className={cn("size-16 shrink-0 rounded-full object-cover drop-shadow-md transition-[filter,transform] duration-300 sm:size-20",
                    m.eligible ? "hover:scale-105" : "opacity-60 grayscale")}
                  data-testid={`milestone-badge-${m.key}`} />
                <div className="min-w-0 flex-1">
                  <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-semibold tracking-wider uppercase", m.claim_status ? "border-forest bg-forest text-cream" : m.eligible ? "border-forest bg-moss-soft text-forest" : "border-tan text-sage")}>
                    {m.claim_status ? CLAIM_LABEL[m.claim_status] : m.eligible ? "Ready to claim" : "Locked"}
                  </span>
                  <div className="mt-1.5 text-sm text-forest">
                    {m.title}
                    {m.threshold !== null && ` (${m.threshold} pts)`} — {m.reward}
                  </div>
                  {!m.eligible && m.progress_note && <div className="text-xs text-sage">{m.progress_note}</div>}
                </div>
                <Button variant={m.eligible && !m.claim_status ? "default" : "outline"} size="sm" disabled={!m.eligible || !!m.claim_status} onClick={() => setClaiming(m)} data-testid={`milestone-claim-${m.key}`}>
                  {m.claim_status ? "Claimed" : m.eligible ? "Claim" : "Locked"}
                </Button>
              </div>
            </li>
          ))}
        </ol>
      </Panel>

      <Panel className="mt-5" title="Points History" testId="rewards-points-history">
        {(history ?? []).length === 0 ? (
          <EmptyState>No points earned yet. Complete skill levels to start earning.</EmptyState>
        ) : (
          <ul className="divide-y divide-tan/60">
            {history!.map((h) => (
              <li key={h.id} className="flex items-center justify-between gap-3 py-2.5 text-sm" data-testid={`points-row-${h.id}`}>
                <span className="text-forest">{h.reason}</span>
                <span className="flex items-center gap-3">
                  <span className="text-xs text-sage">{format(new Date(h.created_at), "dd/MM/yyyy")}</span>
                  <b className="font-serif-num text-forest">+{h.points}</b>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Panel>
      {claiming && activeDog && <ClaimDialog key={claiming.key} dogId={activeDog.id} reward={claiming} onClose={() => setClaiming(null)} />}
    </div>
  );
}
