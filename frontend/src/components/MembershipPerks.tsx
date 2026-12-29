import { BookOpen, Footprints, KeyRound, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";

const OTHERS = [
  { icon: KeyRound, text: "Every skill unlocked for all your dogs — yours to keep, even if you cancel" },
  { icon: Footprints, text: "Free places on official Wild Hound walks and member-organised community walks" },
  { icon: BookOpen, text: "Trail-Ready guide, packing list, emergency plan and medical card" },
];

/** What membership includes, with Find Your Pack highlighted as the headline perk. */
export function MembershipPerks({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <div className={cn("grid gap-2", className)} data-testid="membership-perks">
      <div className="relative overflow-hidden rounded-xl border border-[#E3C56B] bg-gradient-to-br from-[#FBEFC6] to-[#F6E3A8]/60 p-3 shadow-[0_2px_10px_rgba(200,150,46,0.18)]"
        data-testid="membership-perk-pack">
        <span className="absolute top-2 right-2 rounded-full bg-forest px-2 py-0.5 text-[10px] font-bold tracking-wide text-cream uppercase">Members only</span>
        <div className="flex items-start gap-3 pr-20">
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-forest text-cream"><Users className="size-4.5" /></span>
          <div>
            <b className="font-heading text-base text-forest">Find Your Pack</b>
            <p className="text-sm text-[#5E4A17]">
              Each month we match you with 2–5 nearby owners whose dogs are a good fit — with a suggested halfway meet-up, walk planner and pack chat.
            </p>
            {!compact && <Link to="/connect/pack" className="mt-1 inline-block text-xs font-semibold text-forest underline" data-testid="membership-perk-pack-link">See how packs work</Link>}
          </div>
        </div>
      </div>
      {!compact && (
        <ul className="grid gap-1.5 text-sm text-sage">
          {OTHERS.map(({ icon: Icon, text }) => (
            <li key={text} className="flex items-start gap-2"><Icon className="mt-0.5 size-4 shrink-0 text-forest" /> {text}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
