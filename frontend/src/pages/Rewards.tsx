import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Mountain } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { EmptyState, PageHeader, Panel, PhaseNote, ProgressBar } from "@/components/ui-kit";
import { apiGet } from "@/lib/api";
import { useActiveDog, useConfig, useOverview } from "@/lib/hooks";
import type { Milestone } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function Rewards() {
  const { activeDog } = useActiveDog();
  const { data: ov } = useOverview(activeDog?.id);
  const { data: cfg } = useConfig();
  const { data: milestones, isError } = useQuery({ queryKey: ["milestones"], queryFn: () => apiGet<Milestone[]>("/milestones") });
  const points = ov?.points ?? 0;
  const target = ov?.next_rank?.threshold ?? 75;

  return (
    <div>
      <PageHeader title="Points & Rewards" />
      <Panel className="border-[#CDBB8A]" testId="rewards-journey">
        <div className="text-[11px] font-semibold tracking-[0.1em] text-[#8C6A38] uppercase">Trail Reward Journey</div>
        <div className="mt-1 font-serif-num text-4xl text-forest" data-testid="rewards-points">
          {points} pts
        </div>
        <p className="text-xs text-sage">{ov?.next_rank ? `${ov.next_rank.points_to_go} pts to reach ${ov.next_rank.title}` : "75 pts to reach Trail Dog Starter"}</p>
        <div className="mt-3 flex items-center gap-3 rounded-xl border border-[#CDBB8A] p-3">
          <span className="flex size-11 items-center justify-center rounded-full border-2 border-brick/70 bg-canvas">
            <Mountain className="size-5 text-forest" aria-hidden />
          </span>
          <div>
            <div className="font-heading font-semibold text-forest" data-testid="rewards-badge-title">
              {ov?.rank.title ?? "No Badge Yet"}
            </div>
            <div className="text-xs text-sage">
              {ov?.rank.title ? `You've earned the ${ov.rank.title} badge.` : "Reach 75 points to unlock your first digital badge."}
            </div>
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
          <Button variant="outline" disabled data-testid="rewards-claim-all-button">
            Claim All Open Rewards
          </Button>
        </div>
      </Panel>

      <Panel className="mt-5" title="Milestone Rewards" testId="rewards-milestones">
        <p className="text-sm text-sage">
          <b className="text-forest">Reward delivery:</b> {cfg?.reward_delivery_note}
        </p>
        {isError && <EmptyState>Rewards couldn't load right now.</EmptyState>}
        <ol className="mt-4 grid gap-3 border-l-2 border-cream pl-4">
          {milestones?.map((m) => {
            const reached = m.threshold !== null && points >= m.threshold;
            return (
              <li key={m.key} className="relative" data-testid={`milestone-${m.key}`}>
                <span className={cn("absolute top-5 -left-[23px] size-3 rounded-full border-2 border-tan", reached ? "bg-forest" : "bg-white")} />
                <div className="flex items-center justify-between gap-3 rounded-xl border border-tan bg-white p-3">
                  <div>
                    <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-semibold tracking-wider uppercase", reached ? "border-forest bg-moss-soft text-forest" : "border-tan text-sage")}>
                      {reached ? "Reached" : "Locked"}
                    </span>
                    <div className="mt-1.5 text-sm text-forest">
                      {m.title}
                      {m.threshold !== null && ` (${m.threshold} pts)`} — {m.reward}
                    </div>
                  </div>
                  <Button variant="outline" size="sm" disabled data-testid={`milestone-claim-${m.key}`}>
                    {reached ? "Claim" : "Locked"}
                  </Button>
                </div>
              </li>
            );
          })}
        </ol>
        <PhaseNote>Reward claiming and fulfilment tracking open in Phase 3.</PhaseNote>
      </Panel>

      <Panel className="mt-5" title="Points History" testId="rewards-points-history">
        <EmptyState>No points earned yet. Points appear here as you unlock skills, complete stages and book walks.</EmptyState>
      </Panel>
    </div>
  );
}
