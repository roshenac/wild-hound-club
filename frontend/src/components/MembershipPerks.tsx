import { BookOpen, Footprints, KeyRound, MapPinned, Users, UsersRound } from "lucide-react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";

const PERKS = [
  { icon: Users, title: "Find Your Pack", text: "Get matched each month with 2–5 nearby owners, with a suggested meet-up, walk planner and pack chat." },
  { icon: UsersRound, title: "Training Pods", text: "Practise skills with other local owners and keep each other motivated." },
  { icon: KeyRound, title: "All skills unlocked", text: "Unlock every training skill for all your dogs. Skills you unlock are yours to keep." },
  { icon: Footprints, title: "Walk together for free", text: "Book free places on official Wild Hound walks and community walks." },
  { icon: MapPinned, title: "Organise community walks", text: "Create and organise walks for members in your area." },
  { icon: BookOpen, title: "Be ready for every walk", text: "Get the full guide, tickable dog and human kit lists, and pre-walk checks saved across devices and printable on one page. Your emergency plan has tap-to-call vet and contact numbers, plus a printable dog medical card." },
];

/** A scannable overview of the ways membership helps owners and dogs. */
export function MembershipPerks({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <div className={cn("grid gap-2 sm:grid-cols-2", className)} data-testid="membership-perks">
      {PERKS.filter((_, index) => !compact || index < 4).map(({ icon: Icon, title, text }, index) => (
        <div key={title} className="flex items-start gap-3 rounded-xl border border-tan bg-cream/45 p-3" data-testid={index === 0 ? "membership-perk-pack" : undefined}>
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-forest text-cream"><Icon className="size-4.5" /></span>
          <div className="min-w-0">
            <b className="font-heading text-sm text-forest">{title}</b>
            <p className="text-xs leading-relaxed text-sage">{text}</p>
            {index === 0 && !compact && <Link to="/connect/pack" className="mt-1 inline-block text-xs font-semibold text-forest underline" data-testid="membership-perk-pack-link">See how packs work</Link>}
          </div>
        </div>
      ))}
    </div>
  );
}
