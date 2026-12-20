import { PageHeader, Panel } from "@/components/ui-kit";
import { useConfig } from "@/lib/hooks";

const TODO = "PLACEHOLDER — content to be supplied by Wild Hound Club.";

export default function About() {
  const { data: cfg } = useConfig();
  const sections: { id: string; title: string; body: React.ReactNode }[] = [
    { id: "what", title: "What Wild Hound Is", body: TODO },
    { id: "how", title: "How It Works", body: TODO },
    {
      id: "progression",
      title: "How Progression Works",
      body: "Each of the 14 skills has five stages: Teaching Basics (+5), Building Reliability (+5), Real-World Practice (+5), Pass Criteria (+20) and Stretch Goal (+8). Trail Etiquette Pro unlocks only after the first 13 skills are passed.",
    },
    {
      id: "points",
      title: "Points",
      body: `Unlock a skill: +${cfg?.unlock_skill_points ?? 10} pts. Buy membership: +${cfg?.membership_points ?? 20} pts. Book a walk: +${cfg?.walk_booking_points ?? 12} pts. Plus stage points as you progress.`,
    },
    { id: "rewards", title: "Rewards", body: "Trail ranks start at Trail Dog Starter (75 pts) and run to Trail Dog Master (1250 pts), with digital badges, app titles, stickers and physical milestone rewards." },
    { id: "packing", title: "Free Trail Packing Guide", body: `${TODO} (downloadable guide to be uploaded by an admin)` },
    { id: "contact", title: "Contact", body: TODO },
    {
      id: "install",
      title: "Install on Your Phone",
      body: "iPhone: open this site in Safari, tap Share, then “Add to Home Screen”. Android: open in Chrome, tap the ⋮ menu, then “Install app” or “Add to Home screen”.",
    },
  ];
  return (
    <div>
      <PageHeader title="About & FAQ" />
      <div className="grid gap-3">
        {sections.map((s) => (
          <details key={s.id} className="group rounded-[14px] border border-tan bg-white" data-testid={`about-section-${s.id}`}>
            <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3.5 font-heading text-lg text-forest">
              {s.title}
              <span className="text-sage transition-transform duration-200 group-open:rotate-45">+</span>
            </summary>
            <div className="px-4 pb-4 text-sm leading-relaxed text-sage">{s.body}</div>
          </details>
        ))}
      </div>
      <Panel className="mt-5 text-xs text-sage">About content will be editable by admins in Phase 6.</Panel>
    </div>
  );
}
