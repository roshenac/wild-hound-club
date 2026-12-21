import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Lock } from "lucide-react";
import { apiGet } from "@/lib/api";
import type { SkillCard } from "@/lib/types";
import { cn } from "@/lib/utils";

export const skillBadgeSrc = (slug: string) => `/badges/skill-${slug}.png`;
export const useDogSkills = (dogId?: string) =>
  useQuery({ queryKey: ["dog-skills", dogId], queryFn: () => apiGet<SkillCard[]>(`/dogs/${dogId}/skills`), enabled: !!dogId });

/** One badge per Wild Hound skill, earned when a dog passes all four levels (Skill Master). Unearned badges are greyed out. */
export function SkillBadges({ dogId }: { dogId: string }) {
  const { data: skills, isLoading } = useDogSkills(dogId);
  if (isLoading) return <div className="h-40 animate-pulse rounded-[14px] bg-cream" />;
  if (!skills) return null;
  const passed = skills.filter((s) => s.status === "passed").length;
  return (
    <section className="mb-6" data-testid="skill-badges">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 className="font-heading text-xl font-semibold text-forest">Skill badges</h2>
        <span className="text-sm text-sage" data-testid="skill-badges-count">{passed} of {skills.length} earned</span>
      </div>
      <div className="grid grid-cols-3 gap-3 sm:grid-cols-5 lg:grid-cols-7">
        {skills.map((s, i) => {
          const has = s.status === "passed";
          return (
            <Link key={s.slug} to={`/skills/${s.slug}`} style={{ animationDelay: `${i * 30}ms` }}
              className="group flex animate-rise flex-col items-center text-center" data-testid={`skill-badge-${s.slug}`} data-earned={has}>
              <span className="relative">
                <img src={skillBadgeSrc(s.slug)} alt="" loading="lazy"
                  className={cn("size-20 rounded-full transition-[transform,filter,opacity] duration-300 group-hover:scale-105 sm:size-24",
                    has ? "shadow-[0_4px_14px_rgba(29,53,37,0.25)]" : "opacity-40 grayscale")} />
                {!has && <Lock className="absolute right-1 bottom-1 size-5 rounded-full bg-white p-1 text-sage shadow" aria-hidden />}
              </span>
              <span className={cn("mt-2 text-xs leading-tight font-semibold", has ? "text-forest" : "text-sage/70")}>{s.name}</span>
              <span className="text-[10px] text-sage">{has ? "Skill Master" : s.status === "in_progress" ? "In progress" : s.status === "locked" ? "Locked" : "Not started"}</span>
            </Link>
          );
        })}
      </div>
    </section>
  );
}
