import { Link } from "react-router-dom";
import { AdminFreeButton } from "@/components/AdminShortcut";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ChevronDown, Lock, Star } from "lucide-react";
import { toast } from "sonner";
import { Button, buttonVariants } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { EmptyState, PageHeader } from "@/components/ui-kit";
import { DogAvatar } from "@/components/DogAvatar";
import { apiGet, apiPut, errorMessage } from "@/lib/api";
import { startCheckout } from "@/lib/payments";
import { purchaseAppleMembership, isAppleApp } from "@/lib/appleStore";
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
  const { activeDog, dogs, setActiveDogId } = useActiveDog();
  const { data: cfg } = useConfig();
  const { data: me } = useMe();
  const appleApp = isAppleApp();
  const { data: skills, isError } = useQuery({
    queryKey: ["dog-skills", activeDog?.id],
    queryFn: () => apiGet<SkillCard[]>(`/dogs/${activeDog!.id}/skills`),
    enabled: !!activeDog,
  });
  const pay = useMutation({
    mutationFn: (v: { kind: "skill_unlock"; skill_slug: string; admin_free?: boolean }) =>
      startCheckout({ ...v, dog_id: activeDog?.id }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const qc = useQueryClient();
  const joinApple = useMutation({
    mutationFn: purchaseAppleMembership,
    onSuccess: async (result) => {
      if (result === "purchased") {
        await qc.invalidateQueries({ queryKey: ["me"] });
        await qc.invalidateQueries({ queryKey: ["dog-skills"] });
        toast.success("Membership is active. Skills are unlocked for your dogs.");
      } else if (result === "pending") toast.message("Apple is still approving the purchase");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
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
      <PageHeader title="Skills Overview" intro="14 Wild Hound skills arranged by progression." />
      {activeDog && dogs.length > 1 && (
        <div className="mb-4 flex justify-end" data-testid="skills-dog-section">
          <DropdownMenu>
            <DropdownMenuTrigger
              className="flex items-center gap-2 rounded-full border border-tan bg-white py-1.5 pr-3 pl-1.5 text-base font-medium text-forest transition-colors hover:bg-cream focus-visible:ring-2 focus-visible:ring-forest sm:gap-3 sm:py-2 sm:pr-4 sm:text-lg"
              data-testid="skills-dog-select"
            >
              <DogAvatar dog={activeDog} className="size-9 sm:size-10" />
              <span className="max-w-32 truncate">{activeDog.name}</span>
              <ChevronDown className="size-4 shrink-0 text-sage" aria-hidden />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
              <DropdownMenuGroup>
                <DropdownMenuLabel>Choose a dog</DropdownMenuLabel>
              </DropdownMenuGroup>
              {dogs.map((dog) => (
                <DropdownMenuItem key={dog.id} onClick={() => setActiveDogId(dog.id)} data-testid={`skills-dog-option-${dog.id}`}>
                  <DogAvatar dog={dog} className="size-6" />
                  <span className={dog.id === activeDog.id ? "font-semibold" : ""}>{dog.name}</span>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      )}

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
                  {appleApp && me?.membership_status !== "active" ? (
                    <Button variant="outline" disabled={joinApple.isPending} onClick={() => joinApple.mutate()} data-testid={`skill-join-membership-${s.slug}`}>
                      {joinApple.isPending ? "Opening Apple purchase…" : "Join for £15/month to unlock skills"}
                    </Button>
                  ) : !appleApp ? (
                    <Button
                      variant="outline"
                      disabled={pay.isPending}
                      onClick={() => pay.mutate({ kind: "skill_unlock", skill_slug: s.slug })}
                      data-testid={`skill-unlock-${s.slug}`}
                    >
                      {pay.isPending && pay.variables?.kind === "skill_unlock" && pay.variables.skill_slug === s.slug
                        ? "Opening checkout…"
                        : `Unlock for ${gbp(cfg?.skill_unlock_price_gbp)}${cfg?.rewards_visible ? ` (+${cfg.unlock_skill_points ?? 10} pts)` : ""}`}
                    </Button>
                  ) : null}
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
