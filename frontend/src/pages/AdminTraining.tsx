import { useState } from "react";
import { ExternalLink } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, Panel } from "@/components/ui-kit";
import { apiGet, apiPost, apiPut, errorMessage } from "@/lib/api";
import type { Approval, SkillDetail, SkillEdit, SkillRef } from "@/lib/types";
import { ddmm } from "@/pages/Connect";

export function AdminApprovals() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["admin-approvals"], queryFn: () => apiGet<Approval[]>("/admin/approvals") });
  const [feedback, setFeedback] = useState<Record<string, string>>({});
  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) => apiPost(`/admin/approvals/${id}`, { approve, feedback: feedback[id] ?? "" }),
    onSuccess: (_, v) => {
      void qc.invalidateQueries({ queryKey: ["admin-approvals"] });
      toast.success(v.approve ? "Mastery approved — points and Skill Master awarded" : "Sent back with feedback");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="grid gap-3">
      <h2 className="text-xl font-semibold text-forest">Level 4 – Mastery approvals</h2>
      {(data ?? []).length === 0 && <EmptyState testId="admin-approvals-empty">Nothing waiting for approval.</EmptyState>}
      {data?.map((a) => (
        <Panel key={a.id} testId={`admin-approval-${a.id}`}>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <b className="text-forest">{a.dog_name}</b> · {a.skill_name}
            <span className="text-xs text-sage">
              {a.owner_name} ({a.owner_email}) · submitted {a.submitted_at ? ddmm(a.submitted_at) : "—"} · {a.practice_logs} practice logs
            </span>
          </div>
          <div className="mt-2 text-sm text-forest" data-testid={`admin-approval-method-${a.id}`}>
            {a.submission_method === "video" ? (
              <a href={a.video_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 underline underline-offset-2">
                Review submitted video <ExternalLink className="size-3.5" />
              </a>
            ) : <span>In-person assessment requested</span>}
          </div>
          <Textarea className="mt-3" placeholder="Feedback for the owner (optional)" maxLength={1000} value={feedback[a.id] ?? ""} onChange={(e) => setFeedback({ ...feedback, [a.id]: e.target.value })} data-testid={`admin-approval-feedback-${a.id}`} />
          <div className="mt-3 flex gap-2">
            <Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate({ id: a.id, approve: true })} data-testid={`admin-approval-approve-${a.id}`}>
              Approve Mastery
            </Button>
            <Button size="sm" variant="outline" disabled={decide.isPending} onClick={() => decide.mutate({ id: a.id, approve: false })} data-testid={`admin-approval-reject-${a.id}`}>
              Needs more work
            </Button>
          </div>
        </Panel>
      ))}
    </div>
  );
}

function SkillEditor({ slug, onClose }: { slug: string; onClose: () => void }) {
  const qc = useQueryClient();
  const { data: skill } = useQuery({ queryKey: ["skill", slug], queryFn: () => apiGet<SkillDetail>(`/skills/${slug}`) });
  const [f, setF] = useState<SkillEdit | null>(null);
  const form: SkillEdit | null =
    f ?? (skill ? { name: skill.name, description: skill.description, stages: skill.stages.map(({ number, points, objectives, instructions, exercises, guidance }) => ({ number, points, objectives, instructions, exercises, guidance })) } : null);
  const save = useMutation({
    mutationFn: () => apiPut<SkillDetail>(`/admin/skills/${slug}`, form),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["skill", slug] });
      void qc.invalidateQueries({ queryKey: ["skills"] });
      void qc.invalidateQueries({ queryKey: ["skill-progress"] });
      void qc.invalidateQueries({ queryKey: ["dog-skills"] });
      toast.success("Skill saved");
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const setStage = (i: number, patch: Partial<SkillEdit["stages"][number]>) =>
    form && setF({ ...form, stages: form.stages.map((s, j) => (j === i ? { ...s, ...patch } : s)) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl" data-testid="admin-skill-editor">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">Edit skill</DialogTitle>
          <DialogDescription>Exercises become the checklist members tick (one per line).</DialogDescription>
        </DialogHeader>
        {form && (
          <div className="grid gap-4">
            <div className="grid gap-1.5">
              <Label htmlFor="se-name">Name</Label>
              <Input id="se-name" value={form.name} onChange={(e) => setF({ ...form, name: e.target.value })} data-testid="admin-skill-name-input" />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="se-desc">Description</Label>
              <Input id="se-desc" value={form.description} onChange={(e) => setF({ ...form, description: e.target.value })} data-testid="admin-skill-description-input" />
            </div>
            {form.stages.map((st, i) => (
              <fieldset key={st.number} className="grid gap-2 rounded-xl border border-tan p-3" data-testid={`admin-skill-stage-${st.number}`}>
                <legend className="px-1 font-heading text-forest">{skill?.stages[i]?.title}</legend>
                <div className="flex items-center gap-2">
                  <Label htmlFor={`se-pts-${i}`}>Points</Label>
                  <Input id={`se-pts-${i}`} type="number" min={0} max={500} className="w-24" value={st.points} onChange={(e) => setStage(i, { points: Number(e.target.value) })} data-testid={`admin-skill-stage-${st.number}-points`} />
                </div>
                <Textarea placeholder="Objectives" value={st.objectives} onChange={(e) => setStage(i, { objectives: e.target.value })} data-testid={`admin-skill-stage-${st.number}-objectives`} />
                <Textarea placeholder="Instructions" value={st.instructions} onChange={(e) => setStage(i, { instructions: e.target.value })} data-testid={`admin-skill-stage-${st.number}-instructions`} />
                <Textarea placeholder="Exercises — one per line" value={st.exercises.join("\n")} onChange={(e) => setStage(i, { exercises: e.target.value.split("\n") })} data-testid={`admin-skill-stage-${st.number}-exercises`} />
                <Textarea placeholder="Trainer guidance" value={st.guidance} onChange={(e) => setStage(i, { guidance: e.target.value })} data-testid={`admin-skill-stage-${st.number}-guidance`} />
              </fieldset>
            ))}
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!form || save.isPending}
            onClick={() => form && (setF({ ...form, stages: form.stages.map((s) => ({ ...s, exercises: s.exercises.map((x) => x.trim()).filter(Boolean) })) }), save.mutate())}
            data-testid="admin-skill-save-button"
          >
            Save skill
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function AdminSkills() {
  const { data: skills } = useQuery({ queryKey: ["skills"], queryFn: () => apiGet<SkillRef[]>("/skills") });
  const [editing, setEditing] = useState<string | null>(null);
  return (
    <Panel title="Skills & levels" testId="admin-skills">
      <ul className="grid gap-2 sm:grid-cols-2">
        {skills?.map((s) => (
          <li key={s.slug} className="flex items-center justify-between gap-2 rounded-xl border border-tan p-3">
            <span className="text-sm font-medium text-forest">{s.name}</span>
            <Button size="sm" variant="outline" onClick={() => setEditing(s.slug)} data-testid={`admin-skill-edit-${s.slug}`}>
              Edit
            </Button>
          </li>
        ))}
      </ul>
      {editing && <SkillEditor key={editing} slug={editing} onClose={() => setEditing(null)} />}
    </Panel>
  );
}

export function UnlockSkill({ dogId }: { dogId: string }) {
  const { data: skills } = useQuery({ queryKey: ["skills"], queryFn: () => apiGet<SkillRef[]>("/skills") });
  const [slug, setSlug] = useState("");
  const unlock = useMutation({
    mutationFn: () => apiPost(`/admin/dogs/${dogId}/unlocks`, { skill_slug: slug }),
    onSuccess: () => toast.success("Skill unlocked and owner notified"),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const names = Object.fromEntries((skills ?? []).map((s) => [s.slug, s.name]));
  return (
    <div className="mt-2 flex gap-2">
      <Select value={slug} onValueChange={(v: string) => setSlug(v)}>
        <SelectTrigger size="sm" className="flex-1" data-testid={`admin-unlock-select-${dogId}`}>
          <SelectValue>{(v) => names[v as string] ?? "Unlock a skill…"}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {skills?.map((s) => (
            <SelectItem key={s.slug} value={s.slug}>
              {s.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Button size="sm" disabled={!slug || unlock.isPending} onClick={() => unlock.mutate()} data-testid={`admin-unlock-button-${dogId}`}>
        Unlock
      </Button>
    </div>
  );
}
