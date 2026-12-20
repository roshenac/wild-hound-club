import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, PageHeader, Panel, PhaseNote } from "@/components/ui-kit";
import { apiGet } from "@/lib/api";
import type { SkillDetail as Skill } from "@/lib/types";

export default function SkillDetail() {
  const { slug } = useParams();
  const { data: skill, isError } = useQuery({ queryKey: ["skill", slug], queryFn: () => apiGet<Skill>(`/skills/${slug}`) });

  return (
    <div>
      <Link to="/skills" className="mb-4 inline-flex items-center gap-1.5 text-sm text-sage hover:text-forest" data-testid="skill-back-link">
        <ArrowLeft className="size-4" /> All skills
      </Link>
      <PageHeader title={skill?.name ?? "Skill"} intro={skill?.description} />
      {isError && <EmptyState>This skill couldn't be found.</EmptyState>}
      <ol className="relative grid gap-4 border-l-2 border-cream pl-5" data-testid="skill-stages">
        {skill?.stages.map((st) => (
          <li key={st.number} className="relative" data-testid={`skill-stage-${st.number}`}>
            <span className="absolute top-5 -left-[29px] flex size-4 items-center justify-center rounded-full border-2 border-tan bg-white" />
            <Panel>
              <div className="flex items-baseline justify-between gap-3">
                <h3 className="text-lg font-semibold text-forest">
                  Stage {st.number}: {st.title}
                </h3>
                <span className="rounded-full bg-moss-soft px-2.5 py-0.5 text-xs font-semibold text-forest">+{st.points} pts</span>
              </div>
              <dl className="mt-3 grid gap-2 text-sm">
                <div>
                  <dt className="text-[11px] tracking-[0.08em] text-sage uppercase">Objectives</dt>
                  <dd className="text-forest/80">{st.objectives}</dd>
                </div>
                <div>
                  <dt className="text-[11px] tracking-[0.08em] text-sage uppercase">Instructions</dt>
                  <dd className="text-forest/80">{st.instructions}</dd>
                </div>
              </dl>
              <label className="mt-3 flex items-center gap-2 text-sm text-sage">
                <Checkbox disabled data-testid={`skill-stage-${st.number}-complete`} /> Mark stage complete
              </label>
            </Panel>
          </li>
        ))}
      </ol>
      <PhaseNote>Stage content, completion and practice logging arrive in Phase 2. Placeholder text is editable by admins.</PhaseNote>
    </div>
  );
}
