import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, Dog as DogIcon, Footprints, Mountain, Smartphone } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { DogFormDialog } from "@/components/DogFormDialog";
import { MembershipPerks } from "@/components/MembershipPerks";
import { useDogSkills } from "@/components/SkillBadges";
import { DogAvatar } from "@/components/DogAvatar";
import { DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { EmptyState, PageHeader, Panel, ProgressBar, StatTile } from "@/components/ui-kit";
import { gbp, useActiveDog, useConfig, useMe, useOverview } from "@/lib/hooks";
import { useInstallPrompt } from "@/lib/pwa";
import { cn } from "@/lib/utils";
import type { MembershipStatus } from "@/lib/types";

const MEMBERSHIP_STATUS: Record<MembershipStatus, string> = {
  none: "Not active",
  active: "Active",
  past_due: "Payment overdue",
  cancelled: "Cancelled",
  expired: "Expired",
};

function NoDogs() {
  const [open, setOpen] = useState(false);
  return (
    <Panel className="flex flex-col items-start gap-4 bg-gradient-to-br from-white to-cream/60 md:flex-row md:items-center" testId="home-no-dogs">
      <span className="flex size-14 items-center justify-center rounded-full bg-forest text-cream">
        <DogIcon className="size-7" aria-hidden />
      </span>
      <div className="flex-1">
        <h2 className="text-xl font-semibold text-forest">Add your first dog to start the trail</h2>
        <p className="mt-1 text-sm text-sage">Each dog keeps its own skills, practice history and Adventure Passport.</p>
      </div>
      <Button onClick={() => setOpen(true)} data-testid="home-add-first-dog-button">
        Add a dog
      </Button>
      {open && <DogFormDialog open={open} onOpenChange={setOpen} />}
    </Panel>
  );
}

function SkillsDogSelector() {
  const { dogs, activeDog, setActiveDogId } = useActiveDog();
  if (!activeDog || dogs.length === 0) return null;
  const label = (
    <span className="flex items-center gap-2 rounded-full border border-tan bg-white py-1 pr-3 pl-1 text-sm font-medium text-forest">
      <DogAvatar dog={activeDog} className="size-7" />
      <span className="max-w-24 truncate">{activeDog.name}</span>
        {dogs.length > 1 && <ChevronDown className="size-3.5 shrink-0 text-sage" aria-hidden />}
    </span>
  );
  if (dogs.length === 1) return <span data-testid="dashboard-dog-single">{label}</span>;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="rounded-full focus-visible:ring-2 focus-visible:ring-forest" data-testid="dashboard-dog-switcher">
        {label}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuGroup>
          <DropdownMenuLabel>Choose a dog</DropdownMenuLabel>
        </DropdownMenuGroup>
        {dogs.map((dog) => (
          <DropdownMenuItem key={dog.id} onClick={() => setActiveDogId(dog.id)} data-testid={`dashboard-dog-option-${dog.id}`}>
            <DogAvatar dog={dog} className="size-6" />
            <span className={dog.id === activeDog.id ? "font-semibold" : ""}>{dog.name}</span>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export default function Home() {
  const { canInstall, installed, install } = useInstallPrompt();
  const { data: me } = useMe();
  const { data: cfg } = useConfig();
  const { activeDog, dogs, isLoading } = useActiveDog();
  const { data: ov, isError } = useOverview(activeDog?.id);
  const { data: skillCards, isPending: skillsLoading, isError: skillsError, refetch: refetchSkills } = useDogSkills(activeDog?.id);
  const passedSkills = new Set(skillCards?.filter((skill) => skill.status === "passed").map((skill) => skill.slug));
  const o = isError ? undefined : ov;
  const userName = [me?.first_name, me?.last_name].filter(Boolean).join(" ") || "User";

  return (
    <div>
      <PageHeader title="Progress Overview" />
      {!isLoading && dogs.length === 0 && (
        <div className="mb-5">
          <NoDogs />
        </div>
      )}

      <Panel className="animate-rise" testId="home-summary-panel">
        <div className="grid gap-3 sm:grid-cols-2">
          <StatTile
            label="User"
            value={userName}
            testId="home-user-name"
            action={
              <Link to="/account" className={buttonVariants({ variant: "outline", size: "sm" })} data-testid="home-edit-user-link">
                Edit
              </Link>
            }
          />
          {cfg?.rewards_visible && <>
            <StatTile label="Your Trail Rank" value={o?.rank.title ?? "No Rank Yet"} testId="home-rank-value" />
            <StatTile label="Total Points" value={<span className="font-serif-num">{o?.points ?? 0}</span>} testId="home-points-value" />
          </>}
          <StatTile
            label="Skills Unlocked"
            value={<span className="font-serif-num">{o ? `${o.skills_unlocked} / ${o.skills_total}` : "— / 14"}</span>}
            testId="home-skills-unlocked-value"
          />
          <StatTile
            label="Membership"
            value={MEMBERSHIP_STATUS[me?.membership_status ?? "none"]}
            testId="home-membership-status"
            action={
              <Link to="/account" className={buttonVariants({ variant: "outline", size: "sm" })} data-testid="home-membership-link">
                View
              </Link>
            }
          />
        </div>
        {cfg?.rewards_visible && <>
          <div className="mt-4 flex items-center justify-between text-xs text-sage">
            <span data-testid="home-next-rank-text">
              {o?.next_rank ? `${o.next_rank.points_to_go} pts to ${o.next_rank.title}` : o ? "Top rank reached" : "75 pts to Trail Dog Starter"}
            </span>
            <span>{o?.progress_pct ?? 0}%</span>
          </div>
          <div className="mt-2">
            <ProgressBar pct={o?.progress_pct ?? 0} testId="home-rank-progress" />
          </div>
        </>}
      </Panel>

      {me && me.membership_status !== "active" && (
        <Panel className="mt-5 border-honey/50 bg-gradient-to-br from-[#FBF1CE] via-white to-cream" testId="home-membership-invitation">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <span className="grid size-11 shrink-0 place-items-center rounded-full bg-forest text-cream">
                <Footprints className="size-5" aria-hidden />
              </span>
              <div>
                <p className="text-xs font-bold uppercase tracking-wide text-sage">Make more of the club</p>
                <h2 className="mt-0.5 font-heading text-xl text-forest">Bring your pack together</h2>
                <p className="mt-1 text-sm text-sage">
                  Membership is {gbp(cfg?.membership_price_gbp)}/month and brings skills, people and walks together for you and all your dogs.
                </p>
              </div>
            </div>
            <Link to="/account" className={cn(buttonVariants(), "shrink-0 sm:self-center")} data-testid="home-join-membership-link">
              Explore membership
            </Link>
          </div>
          <MembershipPerks className="mt-4" compact />
        </Panel>
      )}

      <Panel className="mt-5 animate-rise" testId="home-unlocked-skills">
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-forest">Unlocked Skills</h2>
          <SkillsDogSelector />
        </div>
        {skillsLoading && activeDog ? (
          <div className="h-10 animate-pulse rounded-full bg-cream" role="status" aria-label="Loading unlocked skills" />
        ) : skillsError && activeDog ? (
          <div className="flex flex-wrap items-center gap-2 text-sm text-sage" data-testid="home-unlocked-skills-error">
            <span>Skills couldn’t load. Please try again.</span>
            <Button variant="outline" size="sm" onClick={() => void refetchSkills()} data-testid="home-unlocked-skills-retry">Retry</Button>
          </div>
        ) : o && o.unlocked_skills.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {o.unlocked_skills.map((s) => (
              <Link
                key={s.slug}
                to={`/skills/${s.slug}`}
                data-testid={`home-unlocked-skill-${s.slug}`}
                className={cn(
                  "rounded-full border px-3.5 py-2 text-xs font-semibold transition-colors",
                  passedSkills.has(s.slug)
                    ? "border-forest bg-moss-soft text-forest hover:bg-moss-soft/80"
                    : "border-tan text-forest hover:bg-cream",
                )}
              >
                {s.name}
              </Link>
            ))}
          </div>
        ) : (
          <EmptyState>Add a dog to see its unlocked skills.</EmptyState>
        )}
      </Panel>

      <Panel className="mt-5 animate-rise" title="Activity Snapshot" testId="home-activity">
        <div className="grid gap-3 sm:grid-cols-2">
          <StatTile label="Assessments Booked" value={o?.activity.assessments_booked ?? 0} testId="home-assessments-booked" />
          <StatTile label="Walks Booked" value={o?.activity.walks_booked ?? 0} testId="home-walks-booked" />
          <StatTile label="Walks Attended" value={o?.activity.walks_attended ?? 0} testId="home-walks-attended" />
        </div>
      </Panel>

      <Panel className="mt-5 flex items-center gap-4 bg-forest text-cream" testId="home-cloud-sync-note">
        <Mountain className="size-8 shrink-0 text-cream/80" aria-hidden />
        <div className="text-sm">
          <div className="font-heading text-base">Your progress is saved to your account</div>
          <p className="text-cream/75">
            Progress now syncs securely across all your devices, replacing the old manual backup &amp; restore.
          </p>
        </div>
        <Link to="/skills" className={cn(buttonVariants({ variant: "secondary", size: "sm" }), "ml-auto hidden sm:inline-flex")} data-testid="home-view-skills-link">
          View skills
        </Link>
      </Panel>

      <Panel className="mt-5 bg-gradient-to-br from-white to-cream/60" title="Add Wild Hound Club to your phone" testId="home-install-guide">
        <p className="mb-3 text-sm text-sage">Open it from your Home Screen for an app-like experience.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-tan bg-white p-3">
            <h3 className="font-semibold text-forest">iPhone</h3>
            <p className="mt-1 text-sm leading-relaxed text-sage">Open this page in Safari, tap the Share button, choose <b>Add to Home Screen</b>, then tap <b>Add</b>.</p>
          </div>
          <div className="rounded-xl border border-tan bg-white p-3">
            <h3 className="font-semibold text-forest">Android</h3>
            <p className="mt-1 text-sm leading-relaxed text-sage">Open this page in Chrome, tap the ⋮ menu, then choose <b>Install app</b> or <b>Add to Home screen</b>.</p>
          </div>
        </div>
        {installed ? (
          <p className="mt-3 text-sm font-medium text-forest" role="status">Wild Hound Club is already added to this device.</p>
        ) : canInstall && (
          <Button className="mt-3" size="sm" onClick={() => void install()} data-testid="home-install-button">
            <Smartphone className="size-4" /> Install Wild Hound Club
          </Button>
        )}
      </Panel>
    </div>
  );
}
