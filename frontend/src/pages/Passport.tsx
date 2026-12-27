import { useQuery } from "@tanstack/react-query";
import { SkillBadges } from "@/components/SkillBadges";
import { format } from "date-fns";
import { Award, BadgeCheck, Download, Share2, Footprints, MessageSquareQuote, Mountain, Repeat, Route, Star, Trophy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { downloadCertificate, downloadSkillCertificate } from "@/lib/certificate";
import { shareSkillCard } from "@/lib/shareCard";
import { useMe } from "@/lib/hooks";
import { EmptyState, PageHeader, Panel, ProgressBar } from "@/components/ui-kit";
import { apiGet } from "@/lib/api";
import { useActiveDog } from "@/lib/hooks";
import { DogAvatar } from "@/components/DogAvatar";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { Achievement, TrainingLog } from "@/lib/types";
import { cn } from "@/lib/utils";

export const BADGES = [
  { badge: "pack-starter", title: "Pack Starter", how: "Get matched with your first pack", icon: Footprints },
  { badge: "hill-hound", title: "Hill Hound", how: "Attend your first hill walk", icon: Mountain },
  { badge: "consistency-club", title: "Consistency Club", how: "Complete 10 training sessions", icon: Repeat },
  { badge: "wild-hound-graduate", title: "Wild Hound Graduate", how: "Complete a four-week training challenge", icon: Trophy },
  { badge: "skill-master", title: "Skill Master", how: "Complete all four levels of a training skill", icon: Award },
  { badge: "stretch-star", title: "Stretch Star", how: "Complete an optional Stretch Goal", icon: Star },
  { badge: "trail-regular", title: "Trail Regular", how: "Attend three hill walks", icon: Route },
  { badge: "trail-critic", title: "Trail Critic", how: "Have three walk reviews approved", icon: MessageSquareQuote },
  { badge: "assessment-ace", title: "Assessment Ace", how: "Pass an assessment day", icon: BadgeCheck },
];

export default function Passport() {
  const { data: me } = useMe();
  const { activeDog, dogs, setActiveDogId } = useActiveDog();
  const { data: earned } = useQuery({
    queryKey: ["achievements", activeDog?.id],
    queryFn: () => apiGet<Achievement[]>(`/dogs/${activeDog!.id}/achievements`),
    enabled: !!activeDog,
  });
  const { data: logs } = useQuery({ queryKey: ["training-logs"], queryFn: () => apiGet<TrainingLog[]>("/training-logs") });
  const sessions = (logs ?? []).filter((l) => l.dog_id === activeDog?.id).length;
  return (
    <div>
      <PageHeader title="Adventure Passport" intro={activeDog ? `Badges ${activeDog.name} has collected on the trail.` : undefined} />
      {!activeDog && <EmptyState>Add a dog to start their passport.</EmptyState>}
      {activeDog && (
        <>
          <Panel className="mb-5" title="Dog" testId="passport-dog-section">
            {dogs.length > 1 ? (
              <Select value={activeDog.id} onValueChange={setActiveDogId}>
                <SelectTrigger className="w-full max-w-xs" data-testid="passport-dog-select">
                  <SelectValue>{(value) => dogs.find((dog) => dog.id === value)?.name ?? "Choose a dog"}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {dogs.map((dog) => (
                    <SelectItem key={dog.id} value={dog.id}>
                      <span className="flex items-center gap-2"><DogAvatar dog={dog} className="size-6" />{dog.name}</span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <div className="flex items-center gap-2 text-sm font-medium text-forest" data-testid="passport-dog-single">
                <DogAvatar dog={activeDog} className="size-8" />{activeDog.name}
              </div>
            )}
          </Panel>
          <SkillBadges dogId={activeDog.id} />
          <h2 className="mb-3 font-heading text-xl font-semibold text-forest">Adventure badges</h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4" data-testid="passport-badges">
            {BADGES.map((b) => {
              const got = earned?.filter((a) => a.badge === b.badge) ?? [];
              const has = got.length > 0;
              return (
                <div
                  key={b.badge}
                  data-testid={`passport-badge-${b.badge}`}
                  className={cn("flex flex-col items-center rounded-[14px] border p-4 text-center transition-transform duration-200 hover:-translate-y-0.5", has ? "border-forest bg-white" : "border-tan bg-white/60")}
                >
                  <span className={cn("flex size-16 items-center justify-center rounded-full border-[3px]", has ? "border-[#8C6A38] bg-forest text-cream" : "border-dashed border-tan bg-canvas text-sage/50")}>
                    <b.icon className="size-7" aria-hidden />
                  </span>
                  <div className={cn("mt-3 font-heading font-semibold", has ? "text-forest" : "text-forest/50")}>{b.title}</div>
                  <div className="mt-0.5 text-xs text-sage">{has ? `Earned ${format(new Date(got[0].created_at), "dd/MM/yyyy")}${got.length > 1 ? ` · ×${got.length}` : ""}` : b.how}</div>
                  {b.badge === "consistency-club" && !has && (
                    <div className="mt-2 w-full">
                      <ProgressBar pct={Math.min(100, sessions * 10)} />
                      <div className="mt-1 text-[11px] text-sage">{Math.min(sessions, 10)}/10 sessions</div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          <Panel className="mt-5" title="Adventure history" testId="passport-history">
            {(earned ?? []).length === 0 ? (
              <EmptyState>No badges yet. Complete a Training Pod or log sessions to earn your first.</EmptyState>
            ) : (
              <ol className="grid gap-2">
                {earned!.map((a) => {
                  const podId = a.badge === "wild-hound-graduate" ? a.key.split(":")[1] : null;
                  const skillSlug = a.badge === "skill-master" ? a.key.split(":")[2] : null;
                  return (
                    <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-tan p-3 text-sm" data-testid={`passport-history-${a.id}`}>
                      <span className="font-medium text-forest">
                        {a.title} <span className="font-normal text-sage">· {a.detail}</span>
                      </span>
                      <span className="flex items-center gap-3">
                        {skillSlug && (
                          <Button size="sm" variant="outline" onClick={() => void downloadSkillCertificate(activeDog.id, skillSlug, activeDog.name)} data-testid={`passport-skill-certificate-${a.id}`}>
                            <Download className="size-3.5" /> Certificate
                          </Button>
                        )}
                        {skillSlug && (
                          <Button size="sm" variant="ghost" onClick={() => void shareSkillCard({ dogName: activeDog.name, skillName: a.detail, ownerName: me?.first_name || "their owner", date: format(new Date(a.created_at), "d MMM yyyy") })} data-testid={`passport-share-${a.id}`}>
                            <Share2 className="size-3.5" /> Share
                          </Button>
                        )}
                        {podId && (
                          <Button size="sm" variant="outline" onClick={() => void downloadCertificate(podId, activeDog.name)} data-testid={`passport-certificate-${a.id}`}>
                            <Download className="size-3.5" /> Certificate
                          </Button>
                        )}
                        <span className="text-xs text-sage">{format(new Date(a.created_at), "dd/MM/yyyy")}</span>
                      </span>
                    </li>
                  );
                })}
              </ol>
            )}
          </Panel>
        </>
      )}
    </div>
  );
}
