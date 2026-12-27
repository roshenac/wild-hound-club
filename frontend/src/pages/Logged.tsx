import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { ListChecks, Pencil, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LEVEL_LABEL, LogDialog, OUTCOMES } from "@/components/LogDialog";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiDelete, apiGet, apiPost, errorMessage } from "@/lib/api";
import { useActiveDog } from "@/lib/hooks";
import { usePendingLogs } from "@/lib/offline";
import type { SkillRef, TrainingLog } from "@/lib/types";
import { cn } from "@/lib/utils";

const ALL = "__all__";

export default function Logged() {
  const qc = useQueryClient();
  const { dogs } = useActiveDog();
  const [dog, setDog] = useState(ALL);
  const [skill, setSkill] = useState(ALL);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [grouped, setGrouped] = useState(false);
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [editing, setEditing] = useState<TrainingLog | "new" | null>(null);

  useEffect(() => {
    if (dogs.length <= 1) setDog(ALL);
  }, [dogs.length]);

  const params = new URLSearchParams();
  if (dog !== ALL) params.set("dog_id", dog);
  if (skill !== ALL) params.set("skill_slug", skill);
  if (from) params.set("from", from);
  if (to) params.set("to", to);
  const qs = params.toString();
  const { data: logs, isError, isLoading } = useQuery({
    queryKey: ["training-logs", qs],
    queryFn: () => apiGet<TrainingLog[]>(`/training-logs${qs ? `?${qs}` : ""}`),
  });
  const { data: skills } = useQuery({ queryKey: ["skills"], queryFn: () => apiGet<SkillRef[]>("/skills") });
  const skillNames = useMemo(() => Object.fromEntries((skills ?? []).map((s) => [s.slug, s.name])), [skills]);
  const dogNames = Object.fromEntries(dogs.map((d) => [d.id, d.name]));
  const pending = usePendingLogs();

  const del = useMutation({
    mutationFn: () => apiPost("/training-logs/bulk-delete", { ids: [...selected] }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["training-logs"] });
      void qc.invalidateQueries({ queryKey: ["overview"] }); // deleting can take back a day's points
      toast.success(`${selected.size} log${selected.size === 1 ? "" : "s"} deleted`);
      setSelected(new Set());
      setSelecting(false);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const delOne = useMutation({
    mutationFn: (id: string) => apiDelete(`/training-logs/${id}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["training-logs"] });
      await qc.invalidateQueries({ queryKey: ["pod-sessions"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
      toast.success("Session deleted");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const groups = useMemo(() => {
    const list = logs ?? [];
    if (!grouped) return [{ key: "all", title: "", items: list }];
    const map = new Map<string, TrainingLog[]>();
    for (const l of list) {
      const k = l.skill_slug ?? "general";
      map.set(k, [...(map.get(k) ?? []), l]);
    }
    return [...map.entries()].map(([k, items]) => ({ key: k, title: k === "general" ? "General practice" : (skillNames[k] ?? k), items }));
  }, [logs, grouped, skillNames]);

  const toggle = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  };

  return (
    <div>
      <PageHeader
        title="Logged Skills"
        intro="Review all saved practice logs by skill."
        action={
          <Button size="sm" className="shrink-0" aria-label="Log session" onClick={() => setEditing("new")} disabled={dogs.length === 0} data-testid="logged-add-button">
            <Plus className="size-4" /><span className="sm:hidden">Log</span><span className="hidden sm:inline">Log session</span>
          </Button>
        }
      />

      {pending.length > 0 && (
        <Panel title="Waiting to sync" className="mb-4" testId="logged-pending-panel">
          <ul className="grid gap-2">
            {pending.map((p) => (
              <li key={p.local_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-dashed border-tan px-3 py-2 text-sm" data-testid={`logged-pending-${p.local_id}`}>
                <span className="text-forest">
                  {format(new Date(p.date), "dd/MM/yyyy")} · {dogNames[p.dog_id] ?? "Dog"} · {p.skill_slug ? (skillNames[p.skill_slug] ?? p.skill_slug) : "General practice"}
                </span>
                <span className="text-xs text-sage">{p.duration_min} min · saved offline</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}

      <Panel testId="logged-panel">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-sm text-forest" data-testid="logged-total">
            Total Logged Sessions: <b>{logs?.length ?? 0}</b>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant={grouped ? "default" : "outline"} size="sm" onClick={() => setGrouped(!grouped)} data-testid="logged-group-button">
              Group by Skill
            </Button>
            <Button variant={selecting ? "default" : "outline"} size="sm" onClick={() => { setSelecting(!selecting); setSelected(new Set()); }} data-testid="logged-select-multiple-button">
              <ListChecks className="size-4" /> Select Multiple
            </Button>
            {selecting && (
              <Button variant="destructive" size="sm" disabled={selected.size === 0 || del.isPending} onClick={() => del.mutate()} data-testid="logged-delete-selected-button">
                <Trash2 className="size-4" /> Delete {selected.size || ""}
              </Button>
            )}
          </div>
        </div>
        <div className={cn("mt-4 grid grid-cols-2 gap-3", dogs.length > 1 ? "md:grid-cols-4" : "md:grid-cols-3")} data-testid="logged-filters">
          {dogs.length > 1 && <div className="grid gap-1.5">
            <Label>Dog</Label>
            <Select value={dog} onValueChange={(v: string) => setDog(v)}>
              <SelectTrigger className="w-full" data-testid="logged-filter-dog">
                <SelectValue>{(v) => (v === ALL ? "All dogs" : dogNames[v as string])}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>All dogs</SelectItem>
                {dogs.map((d) => (
                  <SelectItem key={d.id} value={d.id}>
                    {d.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>}
          <div className="grid gap-1.5">
            <Label>Skill</Label>
            <Select value={skill} onValueChange={(v: string) => setSkill(v)}>
              <SelectTrigger className="w-full" data-testid="logged-filter-skill">
                <SelectValue>{(v) => (v === ALL ? "All skills" : skillNames[v as string])}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>All skills</SelectItem>
                {skills?.map((s) => (
                  <SelectItem key={s.slug} value={s.slug}>
                    {s.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid min-w-0 gap-1.5">
            <Label htmlFor="lf-from">From</Label>
            <Input id="lf-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} data-testid="logged-filter-from" />
          </div>
          <div className="grid min-w-0 gap-1.5">
            <Label htmlFor="lf-to">To</Label>
            <Input id="lf-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} data-testid="logged-filter-to" />
          </div>
        </div>
      </Panel>

      <div className="mt-5 grid gap-5" data-testid="logged-list">
        {isLoading && <div className="h-24 animate-pulse rounded-[14px] bg-cream/60" />}
        {isError && <EmptyState>Logs couldn't load right now.</EmptyState>}
        {!isLoading && !isError && (logs ?? []).length === 0 && (
          <EmptyState testId="logged-empty">{qs ? "No logs match these filters." : "No sessions logged yet. Open a skill and tap “Log practice”, or use “Log session”."}</EmptyState>
        )}
        {groups.map((g) => (
          <section key={g.key} data-testid={`logged-group-${g.key}`}>
            {g.title && (
              <h2 className="mb-2 text-lg font-semibold text-forest">
                {g.title} <span className="text-sm font-normal text-sage">· {g.items.length}</span>
              </h2>
            )}
            <ul className="grid gap-2">
              {g.items.map((l) => (
                <li
                  key={l.id}
                  data-testid={`logged-item-${l.id}`}
                  className={cn("animate-rise rounded-xl border bg-white p-3 text-sm transition-colors", selected.has(l.id) ? "border-forest bg-moss-soft/40" : "border-tan")}
                >
                  <div className="flex items-start gap-3">
                    {selecting && <Checkbox checked={selected.has(l.id)} onCheckedChange={() => toggle(l.id)} aria-label="Select log" data-testid={`logged-select-${l.id}`} />}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-forest">{l.dog_name}</span>
                        {l.skill_slug && <span className="rounded-full bg-cream px-2 py-0.5 text-[11px] text-forest">{skillNames[l.skill_slug] ?? l.skill_slug}{l.stage ? ` · ${LEVEL_LABEL[l.stage]}` : ""}</span>}
                        {l.pod_id && <span className="rounded-full border border-tan px-2 py-0.5 text-[11px] text-sage">Pod session</span>}
                        <span className="ml-auto text-xs text-sage">
                          {format(new Date(l.date), "dd/MM/yyyy")} · {l.duration_min} min · {OUTCOMES[l.outcome]}
                        </span>
                      </div>
                      {(l.location || l.notes) && (
                        <p className="mt-1 text-sage">
                          {l.location && <b className="font-medium">{l.location}. </b>}
                          {l.notes}
                        </p>
                      )}
                      {l.video_url && (
                        <a className="mt-2 inline-flex text-sm font-medium text-forest underline underline-offset-2" href={l.video_url} target="_blank" rel="noopener noreferrer" data-testid={`logged-video-link-${l.id}`}>
                          View external video
                        </a>
                      )}
                    </div>
                    {!selecting && (
                      <div className="flex shrink-0 gap-0.5">
                        <Button size="icon-sm" variant="ghost" aria-label="Edit log" onClick={() => setEditing(l)} data-testid={`logged-edit-${l.id}`}>
                          <Pencil className="size-4" />
                        </Button>
                        <Button size="icon-sm" variant="ghost" aria-label="Delete log" className="text-brick hover:bg-brick/10" disabled={delOne.isPending}
                          onClick={() => window.confirm(`Delete this ${format(new Date(l.date), "d MMM")} session for ${l.dog_name}?`) && delOne.mutate(l.id)}
                          data-testid={`logged-delete-${l.id}`}>
                          <Trash2 className="size-4" />
                        </Button>
                      </div>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      {editing && <LogDialog key={editing === "new" ? "new" : editing.id} open onClose={() => setEditing(null)} log={editing === "new" ? undefined : editing} />}
    </div>
  );
}
