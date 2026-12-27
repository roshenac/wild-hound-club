import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { CalendarCheck, CalendarPlus, Camera, ExternalLink, Flag, MapPin, Navigation, Send, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { apiBlob, apiGet, apiPost, apiUpload, errorMessage } from "@/lib/api";
import type { Adventure, Pack, PackMessage, PackWalk, PackWalkIn, WalkResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { WeatherChip } from "@/components/WeatherChip";
import { directionsUrl, km } from "@/lib/geo";
import { TEMPER } from "./shared";

const useAdventures = () => useQuery({ queryKey: ["adventures"], queryFn: () => apiGet<Adventure[]>("/adventures") });

const REPLY: Record<WalkResponse, string> = { in: "I'm in", maybe: "Maybe", out: "Can't make it" };

async function addToCalendar(w: PackWalk) {
  try {
    const blob = await apiBlob(`/packs/${w.pack_id}/walks/${w.id}/calendar.ics`);
    const url = URL.createObjectURL(new Blob([blob], { type: "text/calendar" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `${w.title.replace(/[^a-z0-9]+/gi, "-").toLowerCase() || "pack-walk"}.ics`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  } catch {
    toast.error("Couldn't create the calendar event. Please try again.");
  }
}

function googleLink(w: PackWalk) {
  const f = (d: Date) => d.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
  const start = new Date(w.start_at);
  const end = new Date(start.getTime() + 2 * 3600_000);
  const q = new URLSearchParams({ action: "TEMPLATE", text: w.title, dates: `${f(start)}/${f(end)}`, location: w.meeting_point, details: `Pack walk via Wild Hound Club. ${w.note}`.trim() });
  return `https://calendar.google.com/calendar/render?${q}`;
}

function PackPhoto({ packId, id }: { packId: string; id: string }) {
  const { data } = useQuery({ queryKey: ["pack-photo", id], queryFn: () => apiBlob(`/packs/${packId}/photos/${id}`), staleTime: Infinity, retry: false });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    const u = URL.createObjectURL(data);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [data]);
  if (!url) return <div className="aspect-square w-full animate-pulse rounded-lg bg-cream" />;
  return (
    <a href={url} target="_blank" rel="noreferrer" data-testid={`pack-photo-${id}`}>
      <img src={url} alt="Pack walk photo" className="aspect-square w-full rounded-lg object-cover" />
    </a>
  );
}
const NO_ADV = "__none__";

function MeetingPointCard({ pack, onPlan, first }: { pack: Pack; onPlan: () => void; first: boolean }) {
  const mp = pack.meeting_point;
  if (!mp) return null;
  return (
    <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-forest/20 bg-moss-soft/70 p-3" data-testid={`pack-meeting-point-${pack.id}`}>
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-forest text-cream"><MapPin className="size-5" /></span>
      <div className="min-w-0 flex-1">
        <div className="text-xs font-semibold tracking-wide text-sage uppercase">{first ? "Suggested first meet-up" : "Halfway meet-up spot"}</div>
        <div className="font-medium text-forest" data-testid={`pack-meeting-point-name-${pack.id}`}>{mp.kind === "area" ? `Near ${mp.name}` : mp.name}</div>
        <div className="text-xs text-sage">Roughly halfway for everyone — no one lives more than {Math.max(1, Math.round(mp.max_km))} km away.</div>
      </div>
      <div className="flex gap-2">
        <a href={directionsUrl(mp.lat, mp.lng)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-full border border-forest/30 px-3 py-1.5 text-sm font-medium text-forest transition-transform active:scale-95" data-testid={`pack-meeting-point-directions-${pack.id}`}>
          <Navigation className="size-4" /> Directions
        </a>
        <Button size="sm" onClick={onPlan} data-testid={`pack-meeting-point-plan-${pack.id}`}><CalendarPlus className="size-4" /> Plan a walk here</Button>
      </div>
    </div>
  );
}

export function WalkPlanner({ pack }: { pack: Pack }) {
  const qc = useQueryClient();
  const key = ["pack-walks", pack.id];
  const { data: walks } = useQuery({ queryKey: key, queryFn: () => apiGet<PackWalk[]>(`/packs/${pack.id}/walks`) });
  const { data: advs } = useAdventures();
  const favs = (advs ?? []).filter((a) => a.is_favourite || a.id === pack.meeting_point?.adventure_id);
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<PackWalkIn>({ title: "", start_at: "", meeting_point: "", adventure_id: null, note: "" });
  const mp = pack.meeting_point;
  const planHere = () => {
    if (!mp) return;
    setF((cur) => ({ ...cur, title: cur.title || "First pack walk", meeting_point: mp.kind === "area" ? `Near ${mp.name}` : mp.name,
      adventure_id: mp.adventure_id ?? cur.adventure_id }));
    setOpen(true);
    setTimeout(() => document.querySelector(`[data-testid="pack-walk-form-${pack.id}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
  };
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const propose = useMutation({
    mutationFn: () => apiPost<PackWalk>(`/packs/${pack.id}/walks`, { ...f, start_at: new Date(f.start_at).toISOString() }),
    onSuccess: async () => { await refresh(); setOpen(false); setF({ title: "", start_at: "", meeting_point: "", adventure_id: null, note: "" }); toast.success("Walk suggested — your pack has been told"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const respond = useMutation({
    mutationFn: (v: { id: string; response: WalkResponse }) => apiPost<PackWalk>(`/packs/${pack.id}/walks/${v.id}/respond`, { response: v.response }),
    onSuccess: refresh,
    onError: (e) => toast.error(errorMessage(e)),
  });
  const cancel = useMutation({
    mutationFn: (id: string) => apiPost(`/packs/${pack.id}/walks/${id}/cancel`),
    onSuccess: async () => { await refresh(); toast.success("Walk cancelled"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const pickAdventure = (id: string) => {
    const a = favs.find((x) => x.id === id);
    setF({ ...f, adventure_id: a ? a.id : null, title: a && !f.title ? a.title : f.title, meeting_point: a && !f.meeting_point ? a.area : f.meeting_point });
  };
  return (
    <>
    <MeetingPointCard pack={pack} onPlan={planHere} first={!walks?.length} />
    <div className="mt-4" data-testid={`pack-walks-${pack.id}`}>
      <div className="mb-2 flex items-center gap-2">
        <h3 className="text-sm font-semibold tracking-wide text-sage uppercase">Walk plans</h3>
        <Button size="sm" variant="outline" className="ml-auto" onClick={() => setOpen(!open)} data-testid={`pack-walk-suggest-${pack.id}`}>
          <CalendarPlus className="size-4" /> Suggest a walk
        </Button>
      </div>
      {open && (
        <form className="mb-3 grid gap-2 rounded-xl border border-tan p-3" onSubmit={(e) => { e.preventDefault(); propose.mutate(); }} data-testid={`pack-walk-form-${pack.id}`}>
          {favs.length > 0 && (
            <Select value={f.adventure_id ?? NO_ADV} onValueChange={(v: string) => pickAdventure(v)}>
              <SelectTrigger className="w-full" data-testid="pack-walk-adventure-select"><SelectValue>{(v) => (v === NO_ADV ? "From your saved adventures (optional)" : favs.find((a) => a.id === v)?.title)}</SelectValue></SelectTrigger>
              <SelectContent>
                <SelectItem value={NO_ADV}>No adventure</SelectItem>
                {favs.map((a) => <SelectItem key={a.id} value={a.id}>{a.title}</SelectItem>)}
              </SelectContent>
            </Select>
          )}
          <Input placeholder="What's the plan? e.g. Sunday morning ridge walk" maxLength={120} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} data-testid="pack-walk-title-input" />
          <div className="grid gap-2 sm:grid-cols-2">
            <Input type="datetime-local" aria-label="When" value={f.start_at} onChange={(e) => setF({ ...f, start_at: e.target.value })} data-testid="pack-walk-start-input" />
            <Input placeholder="Meeting point" maxLength={200} value={f.meeting_point} onChange={(e) => setF({ ...f, meeting_point: e.target.value })} data-testid="pack-walk-meeting-input" />
          </div>
          <Input placeholder="Note (optional)" maxLength={500} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} data-testid="pack-walk-note-input" />
          <Button type="submit" size="sm" className="justify-self-start" disabled={!f.title.trim() || !f.start_at || propose.isPending} data-testid="pack-walk-submit-button">
            {propose.isPending ? "Sending…" : "Suggest to my pack"}
          </Button>
        </form>
      )}
      {walks?.length === 0 && !open && <p className="text-sm text-sage">No walks planned yet. Suggest one — maybe a weekend favourite?</p>}
      <ul className="grid gap-2">
        {walks?.map((w) => {
          const count = (r: WalkResponse) => w.replies.filter((x) => x.response === r);
          return (
            <li key={w.id} className="rounded-xl border border-tan bg-white p-3" data-testid={`pack-walk-${w.id}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="font-medium text-forest">{w.title}</div>
                  <div className="text-xs text-sage">{format(new Date(w.start_at), "EEE d MMM, HH:mm")}{w.meeting_point ? ` · ${w.meeting_point}` : ""} · suggested by {w.is_mine ? "you" : w.created_by_name}</div>
                  {w.adventure_title && <div className="text-xs text-forest">Adventure: {w.adventure_title}</div>}
                  {w.note && <p className="mt-1 text-sm text-sage">{w.note}</p>}
                  <WeatherChip at={w.start_at} place={w.meeting_point || w.adventure_title} lat={w.adventure_lat} lng={w.adventure_lng} testId={`pack-walk-weather-${w.id}`} />
                </div>
                {w.is_mine && <Button size="sm" variant="ghost" onClick={() => cancel.mutate(w.id)} data-testid={`pack-walk-cancel-${w.id}`}>Cancel walk</Button>}
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {(Object.keys(REPLY) as WalkResponse[]).map((r) => (
                  <Button key={r} size="sm" variant={w.my_response === r ? "default" : "outline"} disabled={respond.isPending} onClick={() => respond.mutate({ id: w.id, response: r })} data-testid={`pack-walk-reply-${r}-${w.id}`}>
                    {REPLY[r]} ({count(r).length})
                  </Button>
                ))}
              </div>
              {w.my_response === "in" && (
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button size="sm" variant="ghost" onClick={() => void addToCalendar(w)} data-testid={`pack-walk-calendar-${w.id}`}>
                    <CalendarCheck className="size-4" /> Add to calendar
                  </Button>
                  <a href={googleLink(w)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 px-2 text-sm text-sage hover:text-forest" data-testid={`pack-walk-google-${w.id}`}>
                    Google Calendar <ExternalLink className="size-3.5" />
                  </a>
                </div>
              )}
              {w.replies.length > 0 && (
                <p className="mt-2 text-xs text-sage" data-testid={`pack-walk-replies-${w.id}`}>
                  {(Object.keys(REPLY) as WalkResponse[]).filter((r) => count(r).length).map((r) => `${REPLY[r]}: ${count(r).map((x) => x.first_name).join(", ")}`).join(" · ")}
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </div>
    </>
  );
}

export function PackChat({ pack }: { pack: Pack }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [photos, setPhotos] = useState<File[]>([]);
  const [walkId, setWalkId] = useState<string>(NO_ADV);
  const fileInput = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const { data: walks } = useQuery({ queryKey: ["pack-walks", pack.id], queryFn: () => apiGet<PackWalk[]>(`/packs/${pack.id}/walks`) });
  const finished = (walks ?? []).filter((w) => new Date(w.start_at) <= new Date());
  const { data: msgs } = useQuery({ queryKey: ["pack-messages", pack.id], queryFn: () => apiGet<PackMessage[]>(`/packs/${pack.id}/messages`), refetchInterval: 15000 });
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [msgs?.length]);
  const send = useMutation({
    mutationFn: () => {
      if (!photos.length) return apiPost<PackMessage>(`/packs/${pack.id}/messages`, { text });
      const fd = new FormData();
      photos.forEach((p) => fd.append("files", p));
      fd.append("text", text);
      if (walkId !== NO_ADV) fd.append("walk_id", walkId);
      return apiUpload<PackMessage>(`/packs/${pack.id}/photos`, fd);
    },
    onSuccess: async () => {
      setText("");
      setPhotos([]);
      setWalkId(NO_ADV);
      if (fileInput.current) fileInput.current.value = "";
      await qc.invalidateQueries({ queryKey: ["pack-messages", pack.id] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const [reportId, setReportId] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const report = useMutation({
    mutationFn: (id: string) => apiPost(`/packs/${pack.id}/messages/${id}/report`, { reason: reason.trim() }),
    onSuccess: () => {
      setReportId(null);
      setReason("");
      toast.success("Thanks — the Wild Hound team will review this message");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="mt-4" data-testid={`pack-chat-${pack.id}`}>
      <Dialog open={!!reportId} onOpenChange={(open) => {
        if (!open && !report.isPending) { setReportId(null); setReason(""); }
      }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Report a concern</DialogTitle>
            <DialogDescription>Admins review the message and any photos privately. Your report won’t appear in the pack chat.</DialogDescription>
          </DialogHeader>
          <Label htmlFor="pack-report-reason">What concerns you about this message?</Label>
          <Textarea id="pack-report-reason" maxLength={500} value={reason} disabled={report.isPending} onChange={(e) => setReason(e.target.value)} />
          <Button disabled={report.isPending || reason.trim().length < 3} onClick={() => reportId && report.mutate(reportId)}>Send report</Button>
        </DialogContent>
      </Dialog>
      <h3 className="mb-2 text-sm font-semibold tracking-wide text-sage uppercase">Pack chat</h3>
      <div className="grid max-h-80 gap-2 overflow-y-auto rounded-xl bg-cream/50 p-3">
        {msgs?.length === 0 && <p className="text-sm text-sage">Say hello and suggest a first walk!</p>}
        {msgs?.map((m) => (
          <div key={m.id} className={cn("group max-w-[85%] rounded-xl px-3 py-2 text-sm", m.is_me ? "justify-self-end bg-forest text-cream" : "bg-white text-forest")} data-testid={`pack-message-${m.id}`}>
            <div className="text-[11px] opacity-70">{m.author_name} · {format(new Date(m.created_at), "d MMM HH:mm")}</div>
            {m.walk_title && <div className="flex items-center gap-1 text-[11px] font-semibold opacity-80"><MapPin className="size-3" /> {m.walk_title}</div>}
            {m.photo_ids.length > 0 && (
              <div className={cn("my-1 grid gap-1", m.photo_ids.length > 1 ? "grid-cols-2" : "grid-cols-1")}>
                {m.photo_ids.map((id) => <PackPhoto key={id} packId={pack.id} id={id} />)}
              </div>
            )}
            {m.text && <p className="whitespace-pre-line">{m.text}</p>}
            {!m.is_me && (
              <button className="mt-1 inline-flex items-center gap-1 text-[11px] text-sage hover:text-brick" onClick={() => setReportId(m.id)} data-testid={`pack-report-${m.id}`}>
                <Flag className="size-3" /> Report
              </button>
            )}
          </div>
        ))}
        <div ref={end} />
      </div>
      {photos.length > 0 && (
        <div className="mt-2 grid gap-2 rounded-xl border border-tan p-2" data-testid={`pack-photo-preview-${pack.id}`}>
          <div className="flex flex-wrap items-center gap-2 text-xs text-forest">
            {photos.map((p, i) => (
              <span key={i} className="inline-flex items-center gap-1 rounded-full bg-cream px-2 py-0.5">
                {p.name.slice(0, 18)}
                <button type="button" aria-label="Remove photo" onClick={() => setPhotos(photos.filter((_, j) => j !== i))}><X className="size-3" /></button>
              </span>
            ))}
          </div>
          {finished.length > 0 && (
            <Select value={walkId} onValueChange={(v: string) => setWalkId(v)}>
              <SelectTrigger size="sm" className="w-full" data-testid={`pack-photo-walk-select-${pack.id}`}>
                <SelectValue>{(v) => (v === NO_ADV ? "Which walk? (optional)" : finished.find((w) => w.id === v)?.title)}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NO_ADV}>Not from a planned walk</SelectItem>
                {finished.map((w) => <SelectItem key={w.id} value={w.id}>{w.title} · {format(new Date(w.start_at), "d MMM")}</SelectItem>)}
              </SelectContent>
            </Select>
          )}
        </div>
      )}
      <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim() || photos.length) send.mutate(); }}>
        <input ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp,image/heic" multiple hidden
          onChange={(e) => {
            const list = Array.from(e.target.files ?? []);
            if (list.length > 4) toast.error("Up to 4 photos at a time");
            setPhotos(list.slice(0, 4));
          }}
          data-testid={`pack-photo-input-${pack.id}`} />
        <Button type="button" size="icon" variant="outline" aria-label="Add photos" onClick={() => fileInput.current?.click()} data-testid={`pack-photo-button-${pack.id}`}><Camera className="size-4" /></Button>
        <Input value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} placeholder="Message your pack" data-testid={`pack-chat-input-${pack.id}`} />
        <Button type="submit" size="icon" aria-label="Send" disabled={(!text.trim() && !photos.length) || send.isPending} data-testid={`pack-chat-send-${pack.id}`}><Send className="size-4" /></Button>
      </form>
    </div>
  );
}

export function PackMembers({ pack }: { pack: Pack }) {
  return (
    <ul className="grid gap-2 sm:grid-cols-2">
      {pack.members.map((m) => (
        <li key={m.user_id} className="rounded-xl border border-tan p-3 text-sm" data-testid={`pack-member-${m.user_id}`}>
          <div className="font-medium text-forest">{m.first_name}{m.is_me && " (you)"} <span className="text-xs text-sage">{m.area}</span></div>
          <div className="text-xs text-sage">{m.dogs.map((d) => d.name + (d.breed ? ` (${d.breed})` : "")).join(", ")}</div>
          {m.bio && <p className="mt-1 text-sage">{m.bio}</p>}
          {m.temperament && <p className="mt-1 text-xs text-forest">{TEMPER[m.temperament]}{m.behaviour_notes ? ` — ${m.behaviour_notes}` : ""}</p>}
        </li>
      ))}
    </ul>
  );
}

