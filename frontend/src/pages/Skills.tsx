import { Link } from "react-router-dom";
import { AdminFreeButton } from "@/components/AdminShortcut";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Lock, Star } from "lucide-react";
import { toast } from "sonner";
import { Button, buttonVariants } from "@/components/ui/button";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiGet, apiPut, errorMessage } from "@/lib/api";
import { openBillingPortal, startCheckout } from "@/lib/payments";
import { gbp, useActiveDog, useConfig, useMe } from "@/lib/hooks";
import type { SkillCard } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS_LABEL: Record<SkillCard["status"], string> = {
  locked: "Locked",
  not_started: "Not started",
  in_progress: "In progress",
  passed: "Passed",
};

export default function Skills() {
  const { activeDog } = useActiveDog();
  const { data: cfg } = useConfig();
  const { data: me } = useMe();
  const { data: skills, isError } = useQuery({
    queryKey: ["dog-skills", activeDog?.id],
    queryFn: () => apiGet<SkillCard[]>(`/dogs/${activeDog!.id}/skills`),
    enabled: !!activeDog,
  });
  const membershipActive = me?.membership_status === "active";
  const hasMembership = !!me && me.membership_status !== "none";
  const pay = useMutation({
    mutationFn: (v: ({ kind: "membership" } | { kind: "skill_unlock"; skill_slug: string }) & { admin_free?: boolean }) =>
      startCheckout(v.kind === "membership" ? v : { ...v, dog_id: activeDog?.id }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const portal = useMutation({ mutationFn: openBillingPortal, onError: (e) => toast.error(errorMessage(e)) });
  const qc = useQueryClient();
  const key = ["dog-skills", activeDog?.id];
  const fav = useMutation({
    mutationFn: (v: { slug: string; favourite: boolean }) => apiPut<void>(`/skills/${v.slug}/favourite`, { favourite: v.favourite }),
    onMutate: (v) => qc.setQueryData<SkillCard[]>(key, (old) => old?.map((s) => (s.slug === v.slug ? { ...s, is_favourite: v.favourite } : s))),
    onError: (e) => { toast.error(errorMessage(e)); void qc.invalidateQueries({ queryKey: key }); },
    onSettled: () => qc.invalidateQueries({ queryKey: ["dog-skills"] }),
  });
  // favourites first, then skills you can train (unlocked), then locked ones — each keeping the progression order
  const rank = (s: SkillCard) => (s.is_favourite ? 0 : 2) + (s.status === "locked" ? 1 : 0);
  const sorted = skills ? [...skills].sort((a, b) => rank(a) - rank(b) || a.order - b.order) : undefined;

  return (
    <div>
      <PageHeader
        title="Skills Overview"
        intro={
          <>
            <p>14 Wild Hound skills arranged by progression.</p>
            <p className="mt-2" data-testid="skills-pricing-line">
              <b className="text-forest">Pricing:</b> Skill unlock {gbp(cfg?.skill_unlock_price_gbp)} (or free via related hill walk), assessment day{" "}
              {gbp(cfg?.assessment_price_gbp)}, membership {gbp(cfg?.membership_price_gbp)}/month.
            </p>
          </>
        }
      />

      <Panel title="Membership" className="border-[#CDBB8A]" testId="skills-membership-panel">
        <p className="text-sm text-sage">
          Membership is {gbp(cfg?.membership_price_gbp)}/month. It unlocks every skill for all your dogs (yours to keep, even if you cancel) and
          includes free structured hill walk booking. Bookings are logged automatically.
        </p>
        <p className="mt-1 text-sm text-sage" data-testid="skills-membership-status">
          Status: {membershipActive ? "Active" : "Not active"}
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          {hasMembership && me?.membership_status !== "cancelled" && me?.membership_status !== "expired" ? (
            <Button variant="outline" disabled={portal.isPending} onClick={() => portal.mutate()} data-testid="skills-manage-membership-button">
              {portal.isPending ? "Opening…" : "Manage membership"}
            </Button>
          ) : (
            <Button disabled={pay.isPending} onClick={() => pay.mutate({ kind: "membership" })} data-testid="skills-buy-membership-button">
              {pay.isPending && pay.variables?.kind === "membership" ? "Opening secure checkout…" : `Buy Membership (+${cfg?.membership_points ?? 20} pts)`}
            </Button>
          )}
          {!membershipActive && (
            <AdminFreeButton label="activate membership free" pending={pay.isPending && pay.variables?.kind === "membership" && pay.variables.admin_free}
              onClick={() => pay.mutate({ kind: "membership", admin_free: true })} testId="skills-admin-free-membership" />
          )}
        </div>
      </Panel>

      <div className="mt-5 grid gap-4 sm:grid-cols-2" data-testid="skills-grid">
        {!activeDog && <EmptyState testId="skills-no-dog">Add a dog to see which skills are unlocked for them.</EmptyState>}
        {activeDog && isError && <EmptyState>Skills couldn't load right now. Please try again shortly.</EmptyState>}
        {sorted?.map((s, i) => {
          const locked = s.status === "locked";
          const passed = s.status === "passed";
          return (
            <article
              key={s.slug}
              data-testid={`skill-card-${s.slug}`}
              style={{ animationDelay: `${i * 30}ms` }}
              className={cn(
                "flex animate-rise flex-col rounded-[14px] border bg-white p-4 transition-[border-color,box-shadow] duration-200",
                passed ? "border-[#4C8B4F] bg-[#EEF6EA] hover:shadow-[0_4px_20px_rgba(46,110,52,0.15)]"
                  : locked ? "border-tan/70" : "border-[#B9C2B5] hover:shadow-[0_4px_20px_rgba(29,53,37,0.08)]",
              )}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <img src={`/badges/skill-${s.slug}.png`} alt="" loading="lazy" data-testid={`skill-card-badge-${s.slug}`}
                    className={cn("size-11 shrink-0 rounded-full", s.status === "passed" ? "shadow-[0_2px_8px_rgba(29,53,37,0.25)]" : "opacity-35 grayscale")} />
                  <h3 className={cn("text-lg font-semibold", locked ? "text-forest/45" : "text-forest")}>{s.name}</h3>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  <span
                    className={cn("pt-0.5 text-[11px] font-semibold tracking-[0.1em] uppercase",
                      passed ? "inline-flex items-center gap-1 rounded-full bg-[#2E7D32] px-2 py-0.5 text-white" : locked ? "text-brick/70" : "text-sage/60")}
                    data-testid={`skill-status-${s.slug}`}
                  >
                    {passed && <CheckCircle2 className="size-3" />}{STATUS_LABEL[s.status]}
                  </span>
                  <button type="button" onClick={() => fav.mutate({ slug: s.slug, favourite: !s.is_favourite })}
                    aria-label={s.is_favourite ? `Remove ${s.name} from favourites` : `Add ${s.name} to favourites`} aria-pressed={s.is_favourite}
                    className="rounded-full p-1 transition-transform duration-150 hover:scale-110 active:scale-90" data-testid={`skill-favourite-${s.slug}`}>
                    <Star className={cn("size-4", s.is_favourite ? "fill-[#C8962E] text-[#C8962E]" : "text-sage/50")} />
                  </button>
                </div>
              </div>
              <p className={cn("mt-1 text-sm", locked ? "text-sage/60" : "text-sage")}>{s.description}</p>
              <div className="mt-auto pt-4">
                {!locked ? (
                  <Link to={`/skills/${s.slug}`} className={buttonVariants({ variant: "outline" })} data-testid={`skill-view-${s.slug}`}>
                    View Skill
                  </Link>
                ) : s.requires_all_previous ? (
                  <>
                    <Button variant="ghost" disabled data-testid={`skill-unlock-${s.slug}`}>
                      <Lock className="size-3.5" /> Pass Skills 1-13 First
                    </Button>
                    <p className="mt-1 text-xs text-sage/70">Unlocks only after all first 13 skills are passed.</p>
                  </>
                ) : (
                  <div className="flex flex-wrap gap-2">
                  <Button
                    variant="outline"
                    disabled={pay.isPending}
                    onClick={() => pay.mutate({ kind: "skill_unlock", skill_slug: s.slug })}
                    data-testid={`skill-unlock-${s.slug}`}
                  >
                    {pay.isPending && pay.variables?.kind === "skill_unlock" && pay.variables.skill_slug === s.slug
                      ? "Opening checkout…"
                      : `Unlock for ${gbp(cfg?.skill_unlock_price_gbp)} (+${cfg?.unlock_skill_points ?? 10} pts)`}
                  </Button>
                  <AdminFreeButton label="unlock free" disabled={pay.isPending} onClick={() => pay.mutate({ kind: "skill_unlock", skill_slug: s.slug, admin_free: true })}
                    testId={`skill-admin-free-unlock-${s.slug}`} />
                  </div>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
