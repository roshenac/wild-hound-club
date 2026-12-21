import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiGet } from "@/lib/api";
import type { Achievement, Dog, RewardState } from "@/lib/types";
import { BADGES } from "@/pages/Passport";
import { skillBadgeSrc, useDogSkills } from "@/components/SkillBadges";

interface Earned { key: string; title: string; img?: string; Icon?: (typeof BADGES)[number]["icon"]; count: number }

/** Every badge this dog has earned so far: milestone rewards (with artwork) plus Adventure Passport badges. */
export function BadgeShelf({ dog }: { dog: Dog }) {
  const { data: rewards } = useQuery({ queryKey: ["rewards", dog.id], queryFn: () => apiGet<RewardState[]>(`/dogs/${dog.id}/rewards`) });
  const { data: achievements } = useQuery({ queryKey: ["achievements", dog.id], queryFn: () => apiGet<Achievement[]>(`/dogs/${dog.id}/achievements`) });
  const { data: skills } = useDogSkills(dog.id);
  if (!rewards || !achievements || !skills) return <div className="mt-4 h-14 animate-pulse rounded-xl bg-cream/70" />;

  const earned: Earned[] = rewards
    .filter((r) => r.claim_status !== null || r.eligible)
    .sort((a, b) => a.order - b.order)
    .map((r) => ({ key: r.key, title: r.title, img: `/badges/${r.key}.png`, count: 1 }));
  for (const s of skills.filter((x) => x.status === "passed")) earned.push({ key: `skill-${s.slug}`, title: `${s.name} — Skill Master`, img: skillBadgeSrc(s.slug), count: 1 });
  for (const b of BADGES.filter((x) => x.badge !== "skill-master")) {  // each skill has its own badge above
    const n = achievements.filter((a) => a.badge === b.badge).length;
    if (n) earned.push({ key: b.badge, title: b.title, Icon: b.icon, count: n });
  }
  const total = rewards.length + skills.length + BADGES.length - 1;
  const shown = earned.slice(0, 7);

  return (
    <div className="mt-4 rounded-xl border border-tan/70 bg-cream/40 p-2.5" data-testid={`dog-badges-${dog.id}`}>
      <div className="mb-2 flex items-center justify-between text-xs">
        <span className="font-semibold tracking-[0.08em] text-sage uppercase">Badges</span>
        <span className="text-sage" data-testid={`dog-badges-count-${dog.id}`}>{earned.length} of {total} collected</span>
      </div>
      {earned.length === 0 ? (
        <p className="text-xs text-sage">No badges yet. Reach 75 points or finish a Training Pod to earn {dog.name}'s first.</p>
      ) : (
        <div className="flex flex-wrap items-center gap-1.5">
          {shown.map((b, i) => (
            <span key={b.key} title={b.count > 1 ? `${b.title} ×${b.count}` : b.title} style={{ animationDelay: `${i * 50}ms` }}
              className="relative grid size-11 animate-rise place-items-center rounded-full bg-white shadow-[0_1px_3px_rgba(29,53,37,0.15)] transition-transform duration-200 hover:-translate-y-0.5 hover:scale-110"
              data-testid={`dog-badge-${dog.id}-${b.key}`}>
              {b.img ? <img src={b.img} alt={b.title} loading="lazy" className="size-11 rounded-full object-cover" />
                : b.Icon && <b.Icon className="size-5 text-forest" aria-label={b.title} />}
              {b.count > 1 && <span className="absolute -right-1 -bottom-1 rounded-full bg-forest px-1 text-[10px] font-bold text-cream">×{b.count}</span>}
            </span>
          ))}
          {earned.length > shown.length && <span className="text-xs font-semibold text-sage">+{earned.length - shown.length}</span>}
          <Link to="/rewards" className="ml-auto text-xs font-semibold text-forest hover:underline" data-testid={`dog-badges-link-${dog.id}`}>See all</Link>
        </div>
      )}
    </div>
  );
}
