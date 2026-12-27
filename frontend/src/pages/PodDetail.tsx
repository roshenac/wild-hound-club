import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format, formatDistanceToNow } from "date-fns";
import { ArrowLeft, Download, EyeOff, Flag, Paperclip, Send, Trash2, Trophy } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { DogAvatar } from "@/components/DogAvatar";
import { EmptyState, Panel, ProgressBar } from "@/components/ui-kit";
import { apiBlob, apiDelete, apiGet, apiPatch, apiPost, apiUpload, errorMessage } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import { MembershipRequired } from "@/components/MembershipRequired";
import type { CheckInIn, Dog, Outcome, PodDetail as Pod, PodMessage, TrainingLog, TrainingLogIn } from "@/lib/types";
import { downloadCertificate } from "@/lib/certificate";
import { cn } from "@/lib/utils";
import { PodStatusPill, ddmm } from "@/pages/Connect";

const OUTCOME: Record<Outcome, string> = { great: "Great session", good: "Good progress", tough: "Tough day" };

function Members({ pod }: { pod: Pod }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {pod.members.map((m) => {
        const dog = m.dog ? ({ ...m.dog, owner_id: m.user_id, date_of_birth: null, created_at: "" } as Dog) : undefined;
        return (
          <div key={m.user_id} className="flex items-center gap-3 rounded-xl border border-tan bg-white p-3" data-testid={`pod-member-${m.user_id}`}>
            <DogAvatar dog={dog} className="size-12" />
            <div className="min-w-0 flex-1">
              <div className="truncate font-medium text-forest">
                {m.first_name} {m.is_me && <span className="text-xs text-sage">(you)</span>} · {m.dog?.name}
              </div>
              {m.progress_visible ? (
                <div className="text-xs text-sage">
                  {m.checkins_done}/{pod.duration_weeks} check-ins · {m.sessions_logged} sessions
                  {m.completed && <span className="ml-1 font-semibold text-forest">· Completed</span>}
                </div>
              ) : (
                <div className="flex items-center gap-1 text-xs text-sage">
                  <EyeOff className="size-3" /> Keeps progress private
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function CheckInPanel({ pod }: { pod: Pod }) {
  const qc = useQueryClient();
  const [form, setForm] = useState<CheckInIn>({ sessions_done: pod.weekly_target_sessions, confidence: 3, note: "" });
  const submit = useMutation({
    mutationFn: () => apiPost(`/pods/${pod.id}/checkins`, form),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["pod", pod.id] });
      await qc.invalidateQueries({ queryKey: ["pods"] });
      toast.success(`Week ${pod.current_week} check-in saved`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Panel title={pod.status === "active" ? `Week ${pod.current_week} check-in` : "Weekly check-in"} testId="pod-checkin-panel">
        {pod.status !== "active" ? (
          <EmptyState>{pod.status === "open" ? `Check-ins open on ${ddmm(pod.start_date)}.` : "This challenge has finished."}</EmptyState>
        ) : pod.current_week_checked_in ? (
          <EmptyState testId="pod-checkin-done">You've checked in for this week. See you next week!</EmptyState>
        ) : (
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              submit.mutate();
            }}
          >
            <div className="grid gap-1.5">
              <Label htmlFor="ci-sessions">Sessions this week (target {pod.weekly_target_sessions})</Label>
              <Input id="ci-sessions" type="number" min={0} max={50} value={form.sessions_done} onChange={(e) => setForm({ ...form, sessions_done: Number(e.target.value) })} data-testid="pod-checkin-sessions-input" />
            </div>
            <div className="grid gap-1.5">
              <Label>How confident does it feel?</Label>
              <div className="flex gap-2" role="radiogroup">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    type="button"
                    key={n}
                    role="radio"
                    aria-checked={form.confidence === n}
                    onClick={() => setForm({ ...form, confidence: n })}
                    data-testid={`pod-checkin-confidence-${n}`}
                    className={cn("size-10 rounded-full border border-tan text-sm font-semibold transition-colors", form.confidence === n ? "bg-forest text-cream" : "bg-white text-forest hover:bg-cream")}
                  >
                    {n}
                  </button>
                ))}
              </div>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="ci-note">Wins, struggles or questions</Label>
              <Textarea id="ci-note" maxLength={1000} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} data-testid="pod-checkin-note-input" />
            </div>
            <Button type="submit" disabled={submit.isPending} data-testid="pod-checkin-submit-button">
              {submit.isPending ? "Saving…" : "Submit check-in"}
            </Button>
          </form>
        )}
      </Panel>
      <Panel title="My check-ins" testId="pod-my-checkins">
        {pod.my_checkins.length === 0 ? (
          <EmptyState>No check-ins yet.</EmptyState>
        ) : (
          <ol className="grid gap-2">
            {pod.my_checkins.map((c) => (
              <li key={c.id} className="rounded-xl border border-tan p-3 text-sm">
                <div className="flex justify-between font-medium text-forest">
                  <span>Week {c.week}</span>
                  <span className="text-xs text-sage">{c.sessions_done} sessions · confidence {c.confidence}/5</span>
                </div>
                {c.note && <p className="mt-1 text-sage">{c.note}</p>}
              </li>
            ))}
          </ol>
        )}
      </Panel>
    </div>
  );
}

function Sessions({ pod }: { pod: Pod }) {
  const qc = useQueryClient();
  const { data: logs } = useQuery({ queryKey: ["pod-sessions", pod.id], queryFn: () => apiGet<TrainingLog[]>(`/pods/${pod.id}/sessions`) });
  const today = format(new Date(), "yyyy-MM-dd");
  const [form, setForm] = useState<TrainingLogIn>({ date: today, duration_min: 15, outcome: "good", location: "", notes: "", video_url: "" });
  const save = useMutation({
    mutationFn: () => apiPost<TrainingLog>(`/pods/${pod.id}/sessions`, form),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["pod-sessions", pod.id] });
      await qc.invalidateQueries({ queryKey: ["pod", pod.id] });
      await qc.invalidateQueries({ queryKey: ["training-logs"] });
      setForm({ ...form, notes: "", location: "", video_url: "" });
      toast.success("Training session logged");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const { data: me } = useMe();
  const del = useMutation({
    mutationFn: (id: string) => apiDelete(`/training-logs/${id}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["pod-sessions", pod.id] });
      await qc.invalidateQueries({ queryKey: ["pod", pod.id] });
      await qc.invalidateQueries({ queryKey: ["training-logs"] });
      toast.success("Session deleted");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <Panel title="Log a session" testId="pod-session-form-panel">
        {pod.status !== "active" ? (
          <EmptyState>Sessions can be logged while the challenge is running.</EmptyState>
        ) : (
          <form
            className="grid gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              save.mutate();
            }}
          >
            <div className="grid grid-cols-2 gap-3">
              <div className="grid gap-1.5">
                <Label htmlFor="s-date">Date</Label>
                <Input id="s-date" type="date" max={today} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} data-testid="pod-session-date-input" />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="s-dur">Minutes</Label>
                <Input id="s-dur" type="number" min={1} max={600} value={form.duration_min} onChange={(e) => setForm({ ...form, duration_min: Number(e.target.value) })} data-testid="pod-session-duration-input" />
              </div>
            </div>
            <div className="grid gap-1.5">
              <Label>Outcome</Label>
              <Select value={form.outcome} onValueChange={(v: string) => setForm({ ...form, outcome: v as Outcome })}>
                <SelectTrigger className="w-full" data-testid="pod-session-outcome-select">
                  <SelectValue>{(v) => OUTCOME[v as Outcome]}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {(Object.keys(OUTCOME) as Outcome[]).map((o) => (
                    <SelectItem key={o} value={o}>
                      {OUTCOME[o]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="s-loc">Location</Label>
              <Input id="s-loc" maxLength={120} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="e.g. local park" data-testid="pod-session-location-input" />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="s-notes">Notes</Label>
              <Textarea id="s-notes" maxLength={2000} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} data-testid="pod-session-notes-input" />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="s-video-url">External video link (optional)</Label>
              <Input id="s-video-url" type="url" inputMode="url" maxLength={2048} value={form.video_url} onChange={(e) => setForm({ ...form, video_url: e.target.value })} placeholder="https://…" data-testid="pod-session-video-url-input" />
              <p className="text-xs text-sage">Wild Hound Club won’t upload or store the video.</p>
            </div>
            <Button type="submit" disabled={save.isPending} data-testid="pod-session-submit-button">
              {save.isPending ? "Saving…" : "Save session"}
            </Button>
          </form>
        )}
      </Panel>
      <Panel title="Pod sessions" testId="pod-sessions-list">
        {(logs ?? []).length === 0 ? (
          <EmptyState>No sessions logged yet.</EmptyState>
        ) : (
          <ul className="grid gap-2">
            {logs!.map((l) => (
              <li key={l.id} className="rounded-xl border border-tan p-3 text-sm" data-testid={`pod-session-${l.id}`}>
                <div className="flex flex-wrap justify-between gap-2">
                  <span className="font-medium text-forest">
                    {l.owner_name} & {l.dog_name}
                  </span>
                  <span className="flex items-center gap-1 text-xs text-sage">
                    {ddmm(l.date)} · {l.duration_min} min · {OUTCOME[l.outcome]}
                    {l.owner_id === me?.user_id && (
                      <Button size="icon-xs" variant="ghost" aria-label="Delete session" className="text-brick hover:bg-brick/10" disabled={del.isPending}
                        onClick={() => window.confirm("Delete this session?") && del.mutate(l.id)} data-testid={`pod-session-delete-${l.id}`}>
                        <Trash2 className="size-3.5" />
                      </Button>
                    )}
                  </span>
                </div>
                {(l.location || l.notes) && (
                  <p className="mt-1 text-sage">
                    {l.location && <b className="font-medium">{l.location}. </b>}
                    {l.notes}
                  </p>
                )}
                {l.video_url && <a className="mt-1 inline-flex text-sm font-medium text-forest underline underline-offset-2" href={l.video_url} target="_blank" rel="noopener noreferrer">View external video</a>}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}

function Media({ podId, m }: { podId: string; m: PodMessage }) {
  const { data } = useQuery({ queryKey: ["pod-media", m.media_id], queryFn: () => apiBlob(`/pods/${podId}/media/${m.media_id}`), staleTime: Infinity, retry: false });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    const u = URL.createObjectURL(data);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [data]);
  if (!url) return <div className="mt-2 h-40 w-64 max-w-full animate-pulse rounded-lg bg-cream" />;
  return m.media_type?.startsWith("video/") ? (
    <video src={url} controls playsInline className="mt-2 max-h-72 w-full max-w-sm rounded-lg bg-black" />
  ) : (
    <img src={url} alt="Shared by a pod member" className="mt-2 max-h-72 max-w-sm rounded-lg object-cover" />
  );
}

function Discussion({ pod }: { pod: Pod }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [reporting, setReporting] = useState<PodMessage | null>(null);
  const [reason, setReason] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const { data: msgs } = useQuery({
    queryKey: ["pod-messages", pod.id],
    queryFn: () => apiGet<PodMessage[]>(`/pods/${pod.id}/messages`),
    refetchInterval: 10_000,
  });
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "nearest" });
  }, [msgs?.length]);
  const refresh = () => qc.invalidateQueries({ queryKey: ["pod-messages", pod.id] });
  const send = useMutation({
    mutationFn: () => apiPost<PodMessage>(`/pods/${pod.id}/messages`, { text }),
    onSuccess: () => {
      setText("");
      void refresh();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const upload = useMutation({
    mutationFn: (f: File) => {
      const fd = new FormData();
      fd.append("file", f);
      fd.append("text", text);
      return apiUpload<PodMessage>(`/pods/${pod.id}/messages/media`, fd);
    },
    onSuccess: () => {
      setText("");
      void refresh();
      toast.success("Shared with your pod");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const report = useMutation({
    mutationFn: () => apiPost(`/pods/${pod.id}/messages/${reporting!.id}/report`, { reason }),
    onSuccess: () => {
      toast.success("Thanks — an admin will review this message");
      setReporting(null);
      setReason("");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Panel testId="pod-discussion">
      <div className="flex max-h-[28rem] min-h-48 flex-col gap-3 overflow-y-auto pr-1" data-testid="pod-messages-list">
        {(msgs ?? []).length === 0 && <EmptyState>Say hello and share what you're working on this week.</EmptyState>}
        {msgs?.map((m) => (
          <div key={m.id} className={cn("group max-w-[85%]", m.is_me ? "self-end text-right" : "self-start")} data-testid={`pod-message-${m.id}`}>
            <div className="text-[11px] text-sage">
              {m.is_me ? "You" : m.author_name} · {formatDistanceToNow(new Date(m.created_at), { addSuffix: true })}
              {!m.is_me && (
                <button className="ml-2 inline-flex items-center gap-0.5 text-sage/70 hover:text-brick" onClick={() => setReporting(m)} aria-label="Report message" data-testid={`pod-message-report-${m.id}`}>
                  <Flag className="size-3" /> Report
                </button>
              )}
            </div>
            <div className={cn("mt-0.5 inline-block rounded-2xl px-3.5 py-2 text-left text-sm", m.is_me ? "bg-forest text-cream" : "border border-tan bg-canvas text-forest")}>
              {m.text && <p className="whitespace-pre-wrap">{m.text}</p>}
              {m.media_id && <Media podId={pod.id} m={m} />}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>
      {pod.is_member && (
        <form
          className="mt-4 flex items-end gap-2 border-t border-tan pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) send.mutate();
          }}
        >
          <input
            ref={fileRef}
            type="file"
            hidden
            accept="video/mp4,video/quicktime,video/webm,image/jpeg,image/png,image/webp"
            data-testid="pod-media-input"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) upload.mutate(f);
              e.target.value = "";
            }}
          />
          <Button type="button" variant="outline" size="icon" aria-label="Share a video or photo" disabled={upload.isPending} onClick={() => fileRef.current?.click()} data-testid="pod-media-button">
            <Paperclip className="size-4" />
          </Button>
          <Textarea rows={1} className="min-h-10 flex-1 resize-none" placeholder={upload.isPending ? "Uploading…" : "Message your pod"} value={text} maxLength={2000} onChange={(e) => setText(e.target.value)} data-testid="pod-message-input" />
          <Button type="submit" size="icon" aria-label="Send" disabled={!text.trim() || send.isPending} data-testid="pod-message-send-button">
            <Send className="size-4" />
          </Button>
        </form>
      )}
      <Dialog open={!!reporting} onOpenChange={(o) => !o && setReporting(null)}>
        <DialogContent data-testid="pod-report-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading text-forest">Report a concern</DialogTitle>
            <DialogDescription>Admins review every report privately. The member won't see who reported it.</DialogDescription>
          </DialogHeader>
          <Textarea placeholder="What's the concern?" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} data-testid="pod-report-reason-input" />
          <DialogFooter>
            <Button variant="outline" onClick={() => setReporting(null)}>
              Cancel
            </Button>
            <Button disabled={reason.trim().length < 3 || report.isPending} onClick={() => report.mutate()} data-testid="pod-report-submit-button">
              Send report
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  );
}

export default function PodDetail() {
  const { podId } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const canAccess = me?.membership_status === "active" || me?.role === "admin";
  const { data: pod, isError, isLoading } = useQuery({ queryKey: ["pod", podId], queryFn: () => apiGet<Pod>(`/pods/${podId}`), enabled: !!me && canAccess });
  const share = useMutation({
    mutationFn: (v: boolean) => apiPatch(`/pods/${podId}/me`, { share_progress: v }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pod", podId] }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const leave = useMutation({
    mutationFn: () => apiPost(`/pods/${podId}/leave`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["pods"] });
      toast.success("You've left the pod");
      navigate("/connect");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const [confirmLeave, setConfirmLeave] = useState(false);
  const [downloading, setDownloading] = useState(false);

  if (me && !canAccess) return <MembershipRequired feature="Training Pods" />;

  return (
    <div>
      <Link to="/connect" className="mb-4 inline-flex items-center gap-1.5 text-sm text-sage hover:text-forest" data-testid="pod-back-link">
        <ArrowLeft className="size-4" /> Training Pods
      </Link>
      {isLoading && <div className="h-40 animate-pulse rounded-[14px] bg-cream/60" />}
      {isError && <EmptyState testId="pod-not-found">This pod couldn't be found, or you're not a member.</EmptyState>}
      {pod && (
        <>
          <header className="mb-5 animate-rise rounded-[14px] bg-forest p-5 text-cream md:p-7" data-testid="pod-header">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-semibold tracking-[0.12em] text-cream/70 uppercase">{pod.category}</span>
              <PodStatusPill status={pod.status} />
            </div>
            <h1 className="mt-2 text-2xl font-semibold sm:text-3xl md:text-4xl" data-testid="pod-name">
              {pod.name}
            </h1>
            <p className="mt-2 max-w-2xl text-cream/80">{pod.objective}</p>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div>
                <div className="text-[11px] tracking-[0.08em] text-cream/60 uppercase">Challenge</div>
                <div className="font-serif-num text-lg" data-testid="pod-week">
                  {pod.status === "open" ? `Starts ${ddmm(pod.start_date)}` : `Week ${pod.current_week} of ${pod.duration_weeks}`}
                </div>
              </div>
              <div>
                <div className="text-[11px] tracking-[0.08em] text-cream/60 uppercase">Members</div>
                <div className="font-serif-num text-lg">
                  {pod.member_count} / {pod.capacity}
                </div>
              </div>
              <div>
                <div className="flex justify-between text-[11px] tracking-[0.08em] text-cream/60 uppercase">
                  <span>Group participation</span>
                  <span data-testid="pod-participation">{pod.participation_pct}%</span>
                </div>
                <div className="mt-2 h-2 overflow-hidden rounded-full bg-cream/20">
                  <div className="h-full origin-left animate-grow rounded-full bg-cream" style={{ width: `${pod.participation_pct}%` }} />
                </div>
              </div>
            </div>
            {pod.my_completed && (
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-2 rounded-full bg-cream px-3 py-1.5 text-sm font-semibold text-forest" data-testid="pod-completed-badge">
                  <Trophy className="size-4" /> Challenge complete — Wild Hound Graduate
                </span>
                <Button
                  size="sm"
                  className="bg-cream text-forest hover:bg-white"
                  disabled={downloading}
                  onClick={async () => {
                    setDownloading(true);
                    await downloadCertificate(pod.id, pod.members.find((m) => m.is_me)?.dog?.name ?? "dog");
                    setDownloading(false);
                  }}
                  data-testid="pod-certificate-download-button"
                >
                  <Download className="size-4" /> {downloading ? "Preparing…" : "Download certificate"}
                </Button>
              </div>
            )}
          </header>

          {pod.is_member && (
            <div className="mb-5 flex flex-wrap items-center gap-4 text-sm">
              <label className="flex items-center gap-2 text-forest">
                <Checkbox checked={pod.my_share_progress} onCheckedChange={(v) => share.mutate(!!v)} data-testid="pod-share-progress-checkbox" />
                Share my progress with the pod
              </label>
              <Button variant="ghost" size="sm" className="ml-auto text-brick" onClick={() => setConfirmLeave(true)} data-testid="pod-leave-button">
                Leave pod
              </Button>
            </div>
          )}

          <Tabs defaultValue="progress">
            <TabsList className="mb-4" data-testid="pod-tabs">
              <TabsTrigger value="progress" data-testid="pod-tab-progress">Progress</TabsTrigger>
              <TabsTrigger value="sessions" data-testid="pod-tab-sessions">Sessions</TabsTrigger>
              <TabsTrigger value="checkin" data-testid="pod-tab-checkin">Check-in</TabsTrigger>
              <TabsTrigger value="chat" data-testid="pod-tab-chat">Discussion</TabsTrigger>
            </TabsList>
            <TabsContent value="progress">
              <Members pod={pod} />
              {pod.status === "active" && (
                <Panel className="mt-4" title="This week">
                  <p className="text-sm text-sage">Aim for {pod.weekly_target_sessions} short sessions, then check in before the week ends.</p>
                  <div className="mt-3">
                    <ProgressBar pct={Math.round((pod.current_week / pod.duration_weeks) * 100)} />
                  </div>
                </Panel>
              )}
            </TabsContent>
            <TabsContent value="sessions">
              <Sessions pod={pod} />
            </TabsContent>
            <TabsContent value="checkin">
              <CheckInPanel pod={pod} />
            </TabsContent>
            <TabsContent value="chat">
              <Discussion pod={pod} />
            </TabsContent>
          </Tabs>

          <Dialog open={confirmLeave} onOpenChange={setConfirmLeave}>
            <DialogContent data-testid="pod-leave-dialog">
              <DialogHeader>
                <DialogTitle className="font-heading text-forest">Leave {pod.name}?</DialogTitle>
                <DialogDescription>Your logged sessions stay in your training log. You can join another pod afterwards.</DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <Button variant="outline" onClick={() => setConfirmLeave(false)}>
                  Stay
                </Button>
                <Button variant="destructive" disabled={leave.isPending} onClick={() => leave.mutate()} data-testid="pod-leave-confirm-button">
                  Leave pod
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </>
      )}
    </div>
  );
}
