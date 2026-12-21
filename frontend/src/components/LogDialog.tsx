import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { apiBlob, apiGet, apiPost, apiPut, apiUpload, errorMessage } from "@/lib/api";
import { useActiveDog } from "@/lib/hooks";
import { isNetworkError, queueLog, useOnline } from "@/lib/offline";
import type { LogMedia, Outcome, PracticeLogIn, SkillDetail, SkillRef, TrainingLog } from "@/lib/types";

export const OUTCOMES: Record<Outcome, string> = { great: "Great session", good: "Good progress", tough: "Tough day" };
export const LEVEL_LABEL: Record<number, string> = { 1: "Level 1 – Foundation", 2: "Level 2 – Developing", 3: "Level 3 – Advanced", 4: "Level 4 – Mastery", 5: "Stretch Goal" };
const NONE = "__none__";

export function LogMediaView({ logId, m }: { logId: string; m: LogMedia }) {
  const { data } = useQuery({ queryKey: ["log-media", m.id], queryFn: () => apiBlob(`/training-logs/${logId}/media/${m.id}`), staleTime: Infinity, retry: false });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    const u = URL.createObjectURL(data);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [data]);
  if (!url) return <div className="size-20 animate-pulse rounded-lg bg-cream" />;
  return m.content_type.startsWith("video/") ? (
    <video src={url} controls playsInline className="h-28 max-w-[12rem] rounded-lg bg-black" />
  ) : (
    <a href={url} target="_blank" rel="noreferrer">
      <img src={url} alt="Practice log" className="size-20 rounded-lg object-cover" />
    </a>
  );
}

export function LogDialog({
  open,
  onClose,
  log,
  defaults,
}: {
  open: boolean;
  onClose: () => void;
  log?: TrainingLog;
  defaults?: { skill_slug?: string; stage?: number };
}) {
  const qc = useQueryClient();
  const { dogs, activeDog } = useActiveDog();
  const today = format(new Date(), "yyyy-MM-dd");
  const [f, setF] = useState<PracticeLogIn>(
    log
      ? { dog_id: log.dog_id, skill_slug: log.skill_slug, stage: log.stage, date: log.date, duration_min: log.duration_min, outcome: log.outcome, location: log.location, notes: log.notes }
      : { dog_id: activeDog?.id ?? "", skill_slug: defaults?.skill_slug ?? null, stage: defaults?.stage ?? null, date: today, duration_min: 15, outcome: "good", location: "", notes: "" },
  );
  const [files, setFiles] = useState<File[]>([]);
  const { data: skills } = useQuery({ queryKey: ["skills"], queryFn: () => apiGet<SkillRef[]>("/skills") });
  const { data: skill } = useQuery({ queryKey: ["skill", f.skill_slug], queryFn: () => apiGet<SkillDetail>(`/skills/${f.skill_slug}`), enabled: !!f.skill_slug });

  const online = useOnline();
  const save = useMutation({
    networkMode: "always", // offline saves go to the on-phone queue instead of pausing
    mutationFn: async () => {
      if (!navigator.onLine && !log) {
        queueLog(f);
        return -1;
      }
      const saved = log ? await apiPut<TrainingLog>(`/training-logs/${log.id}`, f) : await apiPost<TrainingLog>("/training-logs", f);
      let failed = 0;
      for (const file of files) {
        const fd = new FormData();
        fd.append("file", file);
        try {
          await apiUpload(`/training-logs/${saved.id}/media`, fd);
        } catch {
          failed += 1;
        }
      }
      return failed;
    },
    onSuccess: async (failed) => {
      if (failed === -1) {
        toast.success("Saved on this phone — it'll sync when you're back online");
        onClose();
        return;
      }
      await qc.invalidateQueries({ queryKey: ["training-logs"] });
      void qc.invalidateQueries({ queryKey: ["overview"] }); // logging earns daily points
      toast.success(log ? "Practice log updated" : "Practice session saved");
      if (failed) toast.error(`${failed} file(s) didn't upload. You can add them again by editing the log.`);
      onClose();
    },
    onError: (e) => {
      if (!log && isNetworkError(e)) {
        queueLog(f);
        toast.success("Saved on this phone — it'll sync when you're back online");
        onClose();
        return;
      }
      toast.error(errorMessage(e));
    },
  });

  const dogNames = Object.fromEntries(dogs.map((d) => [d.id, d.name]));
  const skillNames = Object.fromEntries((skills ?? []).map((s) => [s.slug, s.name]));
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg" data-testid="log-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">{log ? "Edit practice log" : "Log a practice session"}</DialogTitle>
          <DialogDescription>Record what you practised, where and how it went.</DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-1.5">
              <Label>Dog</Label>
              <Select value={f.dog_id} onValueChange={(v: string) => setF({ ...f, dog_id: v })} disabled={!!log?.pod_id}>
                <SelectTrigger className="w-full" data-testid="log-dog-select">
                  <SelectValue>{(v) => dogNames[v as string] ?? "Choose"}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {dogs.map((d) => (
                    <SelectItem key={d.id} value={d.id}>
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="log-date">Date</Label>
              <Input id="log-date" type="date" max={today} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} data-testid="log-date-input" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-1.5">
              <Label>Skill</Label>
              <Select value={f.skill_slug ?? NONE} onValueChange={(v: string) => setF({ ...f, skill_slug: v === NONE ? null : v, stage: null })}>
                <SelectTrigger className="w-full" data-testid="log-skill-select">
                  <SelectValue>{(v) => (v === NONE ? "General practice" : skillNames[v as string])}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>General practice</SelectItem>
                  {skills?.map((s) => (
                    <SelectItem key={s.slug} value={s.slug}>
                      {s.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid gap-1.5">
              <Label>Level</Label>
              <Select value={f.stage ? String(f.stage) : NONE} onValueChange={(v: string) => setF({ ...f, stage: v === NONE ? null : Number(v) })} disabled={!f.skill_slug}>
                <SelectTrigger className="w-full" data-testid="log-stage-select">
                  <SelectValue>{(v) => (v === NONE ? "Any level" : LEVEL_LABEL[Number(v)])}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>Any level</SelectItem>
                  {(skill?.stages ?? []).map((st) => (
                    <SelectItem key={st.number} value={String(st.number)}>
                      {st.title}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-1.5">
              <Label htmlFor="log-dur">Duration (minutes)</Label>
              <Input id="log-dur" type="number" min={1} max={600} value={f.duration_min} onChange={(e) => setF({ ...f, duration_min: Number(e.target.value) })} data-testid="log-duration-input" />
            </div>
            <div className="grid gap-1.5">
              <Label>Outcome</Label>
              <Select value={f.outcome} onValueChange={(v: string) => setF({ ...f, outcome: v as Outcome })}>
                <SelectTrigger className="w-full" data-testid="log-outcome-select">
                  <SelectValue>{(v) => OUTCOMES[v as Outcome]}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {(Object.keys(OUTCOMES) as Outcome[]).map((o) => (
                    <SelectItem key={o} value={o}>
                      {OUTCOMES[o]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="log-loc">Training location</Label>
            <Input id="log-loc" maxLength={120} value={f.location} onChange={(e) => setF({ ...f, location: e.target.value })} placeholder="e.g. Pendle Hill car park" data-testid="log-location-input" />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="log-notes">Notes</Label>
            <Textarea id="log-notes" maxLength={2000} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} data-testid="log-notes-input" />
          </div>
          {!online && (
            <p className="rounded-lg bg-cream px-3 py-2 text-xs text-forest" data-testid="log-offline-note">
              {log ? "You're offline — editing needs a connection." : "You're offline. This log will be saved on your phone and synced later (photos and videos can be added once online)."}
            </p>
          )}
          <div className="grid gap-1.5">
            <Label htmlFor="log-files">Photos or videos (optional, up to 50 MB each)</Label>
            <Input id="log-files" type="file" multiple disabled={!online} accept="image/jpeg,image/png,image/webp,video/mp4,video/quicktime,video/webm" onChange={(e) => setFiles(Array.from(e.target.files ?? []).slice(0, 6))} data-testid="log-files-input" />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} data-testid="log-cancel-button">
              Cancel
            </Button>
            <Button type="submit" disabled={save.isPending || !f.dog_id || (!online && !!log)} data-testid="log-save-button">
              {save.isPending ? (files.length ? "Uploading…" : "Saving…") : "Save log"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
