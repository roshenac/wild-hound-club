import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, UserPlus, X, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, Panel, ProgressBar } from "@/components/ui-kit";
import { apiDelete, apiGet, apiPost, apiPut, errorMessage } from "@/lib/api";
import type { Dog, MembersResponse, PodDetail, PodIn, Report, SkillRef } from "@/lib/types";
import { PodStatusPill, ddmm } from "@/pages/Connect";

const NONE = "__none__";

function PodForm({ pod, onClose }: { pod?: PodDetail; onClose: () => void }) {
  const qc = useQueryClient();
  const { data: cats } = useQuery({ queryKey: ["pod-categories"], queryFn: () => apiGet<string[]>("/pods/categories") });
  const { data: skills } = useQuery({ queryKey: ["skills"], queryFn: () => apiGet<SkillRef[]>("/skills") });
  const [f, setF] = useState<PodIn>(
    pod
      ? { name: pod.name, objective: pod.objective, category: pod.category, skill_slug: pod.skill_slug, start_date: pod.start_date, duration_weeks: pod.duration_weeks, capacity: pod.capacity, weekly_target_sessions: pod.weekly_target_sessions }
      : { name: "", objective: "", category: "Loose Lead Walking", skill_slug: null, start_date: "", duration_weeks: 4, capacity: 5, weekly_target_sessions: 3 },
  );
  const save = useMutation({
    mutationFn: () => (pod ? apiPut(`/admin/pods/${pod.id}`, f) : apiPost("/admin/pods", f)),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-pods"] });
      await qc.invalidateQueries({ queryKey: ["pods"] });
      toast.success(pod ? "Pod updated" : "Pod created");
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const skillNames = Object.fromEntries((skills ?? []).map((s) => [s.slug, s.name]));
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-lg" data-testid="admin-pod-form-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">{pod ? "Edit pod" : "New training pod"}</DialogTitle>
          <DialogDescription>3–5 members, one clear objective, a set number of weeks.</DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          <div className="grid gap-1.5">
            <Label htmlFor="pf-name">Pod name</Label>
            <Input id="pf-name" required maxLength={80} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="admin-pod-name-input" />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="pf-obj">Training objective</Label>
            <Textarea id="pf-obj" required maxLength={600} value={f.objective} onChange={(e) => setF({ ...f, objective: e.target.value })} data-testid="admin-pod-objective-input" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-1.5">
              <Label>Category</Label>
              <Select value={f.category} onValueChange={(v: string) => setF({ ...f, category: v })}>
                <SelectTrigger className="w-full" data-testid="admin-pod-category-select">
                  <SelectValue>{(v) => v as string}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {cats?.map((c) => (
                    <SelectItem key={c} value={c}>
                      {c}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid gap-1.5">
              <Label>Linked skill</Label>
              <Select value={f.skill_slug ?? NONE} onValueChange={(v: string) => setF({ ...f, skill_slug: v === NONE ? null : v })}>
                <SelectTrigger className="w-full" data-testid="admin-pod-skill-select">
                  <SelectValue>{(v) => (v === NONE ? "None" : skillNames[v as string])}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>None</SelectItem>
                  {skills?.map((s) => (
                    <SelectItem key={s.slug} value={s.slug}>
                      {s.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="col-span-2 grid gap-1.5">
              <Label htmlFor="pf-start">Start date</Label>
              <Input id="pf-start" type="date" required value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} data-testid="admin-pod-start-input" />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="pf-weeks">Weeks</Label>
              <Input id="pf-weeks" type="number" min={1} max={12} value={f.duration_weeks} onChange={(e) => setF({ ...f, duration_weeks: Number(e.target.value) })} data-testid="admin-pod-weeks-input" />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="pf-cap">Places</Label>
              <Input id="pf-cap" type="number" min={3} max={5} value={f.capacity} onChange={(e) => setF({ ...f, capacity: Number(e.target.value) })} data-testid="admin-pod-capacity-input" />
            </div>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="pf-target">Target sessions per week</Label>
            <Input id="pf-target" type="number" min={1} max={14} value={f.weekly_target_sessions} onChange={(e) => setF({ ...f, weekly_target_sessions: Number(e.target.value) })} data-testid="admin-pod-target-input" />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={save.isPending} data-testid="admin-pod-save-button">
              {save.isPending ? "Saving…" : "Save pod"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function AssignDialog({ pod, onClose }: { pod: PodDetail; onClose: () => void }) {
  const qc = useQueryClient();
  const { data: members } = useQuery({ queryKey: ["admin-members"], queryFn: () => apiGet<MembersResponse>("/admin/members") });
  const [uid, setUid] = useState("");
  const [dogId, setDogId] = useState("");
  const { data: dogs } = useQuery({ queryKey: ["admin-member-dogs", uid], queryFn: () => apiGet<Dog[]>(`/admin/members/${uid}/dogs`), enabled: !!uid });
  const assign = useMutation({
    mutationFn: () => apiPost(`/admin/pods/${pod.id}/members`, { user_id: uid, dog_id: dogId }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-pods"] });
      toast.success("Member added and notified");
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const inPod = new Set(pod.members.map((m) => m.user_id));
  const options = (members?.members ?? []).filter((m) => !inPod.has(m.user_id) && m.dog_count > 0);
  const label = (id: string) => {
    const m = options.find((o) => o.user_id === id);
    return m ? [m.first_name, m.last_name].filter(Boolean).join(" ") || m.email : "Choose a member";
  };
  const dogNames = Object.fromEntries((dogs ?? []).map((d) => [d.id, d.name]));
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="admin-pod-assign-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-forest">Add a member to {pod.name}</DialogTitle>
          <DialogDescription>Only members with at least one dog are listed. A dog can be in one active pod at a time.</DialogDescription>
        </DialogHeader>
        <Select value={uid} onValueChange={(v: string) => { setUid(v); setDogId(""); }}>
          <SelectTrigger className="w-full" data-testid="admin-pod-assign-member-select">
            <SelectValue>{(v) => label(v as string)}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {options.map((m) => (
              <SelectItem key={m.user_id} value={m.user_id}>
                {[m.first_name, m.last_name].filter(Boolean).join(" ") || m.email} · {m.email}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {uid && (
          <Select value={dogId} onValueChange={(v: string) => setDogId(v)}>
            <SelectTrigger className="w-full" data-testid="admin-pod-assign-dog-select">
              <SelectValue>{(v) => dogNames[v as string] ?? "Choose their dog"}</SelectValue>
            </SelectTrigger>
            <SelectContent>
              {dogs?.map((d) => (
                <SelectItem key={d.id} value={d.id}>
                  {d.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={!uid || !dogId || assign.isPending} onClick={() => assign.mutate()} data-testid="admin-pod-assign-confirm-button">
            Add to pod
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function AdminPods() {
  const qc = useQueryClient();
  const { data: pods, isError } = useQuery({ queryKey: ["admin-pods"], queryFn: () => apiGet<PodDetail[]>("/admin/pods") });
  const [editing, setEditing] = useState<PodDetail | "new" | null>(null);
  const [assigning, setAssigning] = useState<PodDetail | null>(null);
  const done = () => {
    void qc.invalidateQueries({ queryKey: ["admin-pods"] });
    void qc.invalidateQueries({ queryKey: ["pods"] });
  };
  const removePod = useMutation({ mutationFn: (id: string) => apiDelete(`/admin/pods/${id}`), onSuccess: () => { done(); toast.success("Pod deleted"); }, onError: (e) => toast.error(errorMessage(e)) });
  const cancel = useMutation({ mutationFn: (id: string) => apiPost(`/admin/pods/${id}/cancel`), onSuccess: () => { done(); toast.success("Pod cancelled and members notified"); }, onError: (e) => toast.error(errorMessage(e)) });
  const remove = useMutation({
    mutationFn: ({ pod, uid }: { pod: string; uid: string }) => apiDelete(`/admin/pods/${pod}/members/${uid}`),
    onSuccess: () => { done(); toast.success("Member removed from pod"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-forest">Training Pods</h2>
        <Button onClick={() => setEditing("new")} data-testid="admin-pod-create-button">
          <Plus className="size-4" /> New pod
        </Button>
      </div>
      {isError && <EmptyState>Pods couldn't load.</EmptyState>}
      {pods?.length === 0 && <EmptyState testId="admin-pods-empty">No pods yet. Create the first challenge.</EmptyState>}
      {pods?.map((p) => (
        <Panel key={p.id} testId={`admin-pod-${p.id}`}>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold text-forest">{p.name}</h3>
            <PodStatusPill status={p.status} />
            <span className="text-xs text-sage">
              {p.category} · starts {ddmm(p.start_date)} · {p.duration_weeks} weeks · {p.member_count}/{p.capacity}
            </span>
            <div className="ml-auto flex gap-2">
              <Button size="sm" variant="outline" onClick={() => setAssigning(p)} disabled={p.member_count >= p.capacity || p.status === "cancelled" || p.status === "completed"} data-testid={`admin-pod-assign-${p.id}`}>
                <UserPlus className="size-4" /> Add member
              </Button>
              <Button size="sm" variant="outline" onClick={() => setEditing(p)} data-testid={`admin-pod-edit-${p.id}`}>
                Edit
              </Button>
              {p.status !== "active" && (
                <Button size="sm" variant="ghost" className="text-brick" disabled={removePod.isPending}
                  onClick={() => window.confirm(`Delete “${p.name}”? It will disappear for everyone. Graduates keep their certificates.`) && removePod.mutate(p.id)}
                  data-testid={`admin-pod-delete-${p.id}`}>
                  <Trash2 className="size-4" /> Delete
                </Button>
              )}
              {p.status !== "cancelled" && (
                <Button size="sm" variant="ghost" className="text-brick" onClick={() => cancel.mutate(p.id)} data-testid={`admin-pod-cancel-${p.id}`}>
                  Cancel
                </Button>
              )}
            </div>
          </div>
          <div className="mt-3 flex items-center gap-3 text-xs text-sage">
            <span className="w-36 shrink-0">Participation {p.participation_pct}%</span>
            <ProgressBar pct={p.participation_pct} />
          </div>
          <ul className="mt-3 flex flex-wrap gap-2">
            {p.members.length === 0 && <li className="text-sm text-sage">No members yet.</li>}
            {p.members.map((m) => (
              <li key={m.user_id} className="flex items-center gap-1.5 rounded-full border border-tan py-1 pr-1 pl-3 text-xs text-forest">
                {m.first_name} & {m.dog?.name} · {m.checkins_done}/{p.duration_weeks}
                <button className="rounded-full p-1 hover:bg-brick-soft" aria-label={`Remove ${m.first_name}`} onClick={() => remove.mutate({ pod: p.id, uid: m.user_id })} data-testid={`admin-pod-remove-${p.id}-${m.user_id}`}>
                  <X className="size-3" />
                </button>
              </li>
            ))}
          </ul>
        </Panel>
      ))}
      {editing && <PodForm pod={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
      {assigning && <AssignDialog pod={assigning} onClose={() => setAssigning(null)} />}
    </div>
  );
}

export function AdminReports() {
  const qc = useQueryClient();
  const [preview, setPreview] = useState<string | null>(null);
  const { data: reports, isLoading, isError, refetch } = useQuery({ queryKey: ["admin-reports"], queryFn: () => apiGet<Report[]>("/admin/reports") });
  const resolve = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "dismiss" | "remove_message" }) => apiPost(`/admin/reports/${id}/resolve`, { action }),
    onSuccess: () => { setPreview(null); toast.success("Report resolved"); },
    onSettled: () => qc.invalidateQueries({ queryKey: ["admin-reports"] }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="grid gap-3">
      <h2 className="text-xl font-semibold text-forest">Reports & moderation</h2>
      {isLoading && <p>Loading reports…</p>}
      {isError && <p role="alert">Couldn’t load reports. <Button variant="outline" onClick={() => void refetch()}>Try again</Button></p>}
      {!isError && reports?.length === 0 && <EmptyState testId="admin-reports-empty">No reports. All quiet on the trail.</EmptyState>}
      {!isError && reports?.map((r) => (
        <Panel key={r.id} testId={`admin-report-${r.id}`}>
          <div className="flex flex-wrap items-center gap-2 text-xs text-sage">
            <span className="font-semibold text-forest">{r.pod_name}</span> · reported by {r.reporter_email} · {ddmm(r.created_at)}
            <span className="ml-auto rounded-full bg-cream px-2 py-0.5 font-semibold text-forest">{r.status}</span>
          </div>
          {r.message_text && <p className="mt-2 text-sm text-forest">
            <b>{r.message_author}:</b> “{r.message_text}”
          </p>}
          {!!r.media_types?.length && (
            <div className="mt-2">
              <Button size="sm" variant="outline" aria-expanded={preview === r.id}
                onClick={() => setPreview(preview === r.id ? null : r.id)}>
                {preview === r.id ? "Hide" : "Review"} attachments ({r.media_types.length})
              </Button>
              {preview === r.id && r.media_types.map((type, index) => {
                const src = "/api/admin/reports/" + r.id + "/media/" + index;
                const unavailable = () => toast.error("Attachment unavailable. Refresh the reports before deciding.");
                return type.startsWith("video/")
                  ? <video className="mt-2 max-h-80 max-w-full" key={src} controls preload="none" src={src} onError={unavailable} />
                  : <img className="mt-2 max-h-80 max-w-full" key={src} alt="Reported attachment" src={src} onError={unavailable} />;
              })}
            </div>
          )}
          <p className="mt-1 text-sm text-sage">Reason: {r.reason}</p>
          {r.status === "open" && (
            <div className="mt-3 flex gap-2">
              <Button size="sm" variant="destructive" disabled={resolve.isPending} onClick={() => resolve.mutate({ id: r.id, action: "remove_message" })} data-testid={`admin-report-remove-${r.id}`}>
                Remove message
              </Button>
              <Button size="sm" variant="outline" disabled={resolve.isPending} onClick={() => resolve.mutate({ id: r.id, action: "dismiss" })} data-testid={`admin-report-dismiss-${r.id}`}>
                Dismiss
              </Button>
            </div>
          )}
        </Panel>
      ))}
    </div>
  );
}
