import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { LocateFixed, Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, Panel } from "@/components/ui-kit";
import { apiGet, apiPatch, apiPost, apiPut, errorMessage } from "@/lib/api";
import type { AssessmentResult, Booking, CancelOut, EventIn, EventReportRow, SkillRef, WhcEvent } from "@/lib/types";

const NONE = "__none__";
const toLocal = (iso: string) => format(new Date(iso), "yyyy-MM-dd'T'HH:mm");

interface AssessmentWaitlistRow {
  id: string;
  dog_id: string;
  dog_name: string;
  owner_name: string;
  owner_email: string;
  skill_slug: string;
  skill_name: string;
  created_at: string;
}

function EventDialog({ ev, onClose }: { ev: WhcEvent | "new"; onClose: () => void }) {
  const qc = useQueryClient();
  const editing = ev !== "new" ? ev : null;
  const [f, setF] = useState<EventIn>(
    editing
      ? { kind: editing.kind, title: editing.title, description: editing.description, location: editing.location, lat: editing.lat, lng: editing.lng, start_at: toLocal(editing.start_at), duration_min: editing.duration_min, capacity: editing.capacity, skill_slug: editing.skill_slug, distance_km: editing.distance_km, difficulty: editing.difficulty, dog_suitability: editing.dog_suitability, lead_requirements: editing.lead_requirements, price_gbp: editing.price_gbp }
      : { kind: "walk", title: "", description: "", location: "", lat: null, lng: null, start_at: "", duration_min: 120, capacity: 10, skill_slug: null, price_gbp: 10 },
  );
  const [lookingUp, setLookingUp] = useState(false);
  const { data: skills } = useQuery({ queryKey: ["skills"], queryFn: () => apiGet<SkillRef[]>("/skills") });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, start_at: new Date(f.start_at).toISOString() };
      return editing ? apiPut<WhcEvent>(`/admin/events/${editing.id}`, body) : apiPost<WhcEvent>("/admin/events", body);
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-events"] });
      await qc.invalidateQueries({ queryKey: ["events"] });
      toast.success(editing ? "Event updated" : "Event created");
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const names = Object.fromEntries((skills ?? []).map((s) => [s.slug, s.name]));
  const findMapPin = async () => {
    if (!f.location.trim()) return;
    setLookingUp(true);
    try {
      const place = await apiGet<{ name: string; lat: number; lng: number } | null>(`/admin/geocode?q=${encodeURIComponent(f.location)}`);
      if (!place) toast.error("Couldn't find that place. Add a more specific location.");
      else {
        setF({ ...f, lat: place.lat, lng: place.lng });
        toast.success(`Map pin set for ${place.name}`);
      }
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setLookingUp(false);
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto" data-testid="admin-event-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">{editing ? "Edit event" : "New event"}</DialogTitle>
        </DialogHeader>
        <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-1.5">
              <Label>Type</Label>
              <Select value={f.kind} onValueChange={(v: string) => setF({ ...f, kind: v as EventIn["kind"], price_gbp: v === "walk" ? 10 : 40 })} disabled={!!editing}>
                <SelectTrigger className="w-full" data-testid="admin-event-kind-select">
                  <SelectValue>{(v) => ({ walk: "Official walk", assessment: "Assessment", workshop: "Workshop" }[v as string] ?? "Event")}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="walk">Hill walk</SelectItem>
                  <SelectItem value="assessment">Assessment day</SelectItem>
                  <SelectItem value="workshop">Workshop</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="ev-start">Starts</Label>
              <Input id="ev-start" type="datetime-local" value={f.start_at} onChange={(e) => setF({ ...f, start_at: e.target.value })} data-testid="admin-event-start-input" />
            </div>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="ev-title">Title</Label>
            <Input id="ev-title" maxLength={120} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} data-testid="admin-event-title-input" />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="ev-loc">Meeting point</Label>
            <div className="flex gap-2">
              <Input id="ev-loc" maxLength={200} value={f.location} onChange={(e) => setF({ ...f, location: e.target.value, lat: null, lng: null })} data-testid="admin-event-location-input" />
              <Button type="button" variant="outline" disabled={!f.location.trim() || lookingUp} onClick={() => void findMapPin()} data-testid="admin-event-geocode-button">
                <LocateFixed className="size-4" /> {lookingUp ? "Finding…" : f.lat != null && f.lng != null ? "Update pin" : "Set map pin"}
              </Button>
            </div>
            <span className="text-xs text-sage">{f.lat != null && f.lng != null ? `Map pin set (${f.lat.toFixed(4)}, ${f.lng.toFixed(4)})` : "Set a map pin so members can find this event."}</span>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-1.5">
              <Label htmlFor="ev-dur">Duration (minutes)</Label>
              <Input id="ev-dur" type="number" min={15} max={720} value={f.duration_min} onChange={(e) => setF({ ...f, duration_min: Number(e.target.value) })} data-testid="admin-event-duration-input" />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="ev-cap">Places (dogs)</Label>
              <Input id="ev-cap" type="number" min={1} max={200} value={f.capacity} onChange={(e) => setF({ ...f, capacity: Number(e.target.value) })} data-testid="admin-event-capacity-input" />
            </div>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="ev-price">Price per dog (£). Member walks remain free.</Label>
            <Input id="ev-price" type="number" min="0" max="5000" step="0.01" value={f.price_gbp ?? ""} onChange={(e) => setF({ ...f, price_gbp: e.target.value === "" ? null : Number(e.target.value) })} data-testid="admin-event-price-input" />
          </div>
          {f.kind === "walk" && <>
            <div className="grid grid-cols-2 gap-3">
              <div className="grid gap-1.5"><Label htmlFor="ev-distance">Distance (km)</Label><Input id="ev-distance" type="number" min="0.1" max="100" step="0.1" value={f.distance_km ?? ""} onChange={(e) => setF({ ...f, distance_km: e.target.value ? Number(e.target.value) : null })} /></div>
              <div className="grid gap-1.5"><Label htmlFor="ev-difficulty">Difficulty</Label><Input id="ev-difficulty" maxLength={40} value={f.difficulty ?? ""} onChange={(e) => setF({ ...f, difficulty: e.target.value })} /></div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="grid gap-1.5"><Label htmlFor="ev-suitability">Dog suitability</Label><Input id="ev-suitability" maxLength={500} value={f.dog_suitability ?? ""} onChange={(e) => setF({ ...f, dog_suitability: e.target.value })} /></div>
              <div className="grid gap-1.5"><Label htmlFor="ev-lead">Lead requirements</Label><Input id="ev-lead" maxLength={500} value={f.lead_requirements ?? ""} onChange={(e) => setF({ ...f, lead_requirements: e.target.value })} /></div>
            </div>
          </>}
          {(f.kind === "walk" || f.kind === "assessment") && (
            <div className="grid gap-1.5">
              <Label>{f.kind === "walk" ? "Skill this walk unlocks" : "Skill this assessment is for"}</Label>
              <Select value={f.skill_slug ?? NONE} onValueChange={(v: string) => setF({ ...f, skill_slug: v === NONE ? null : v })}>
                <SelectTrigger className="w-full" data-testid="admin-event-skill-select">
                  <SelectValue>{(v) => (v === NONE ? (f.kind === "walk" ? "None" : "Choose a skill") : names[v as string])}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>{f.kind === "walk" ? "None" : "Choose a skill"}</SelectItem>
                  {skills?.map((s) => <SelectItem key={s.slug} value={s.slug}>{s.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          )}
          <div className="grid gap-1.5">
            <Label htmlFor="ev-desc">Description</Label>
            <Textarea id="ev-desc" maxLength={2000} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} data-testid="admin-event-description-input" />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} data-testid="admin-event-cancel-button">Close</Button>
            <Button type="submit" disabled={save.isPending || !f.title.trim() || !f.start_at || (f.kind === "assessment" && !f.skill_slug)} data-testid="admin-event-save-button">{save.isPending ? "Saving…" : "Save event"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Attendees({ ev, onClose }: { ev: WhcEvent | null; onClose: () => void }) {
  const qc = useQueryClient();
  const { data: rows } = useQuery({ queryKey: ["admin-event-bookings", ev?.id], queryFn: () => apiGet<Booking[]>(`/admin/events/${ev!.id}/bookings`), enabled: !!ev });
  const mark = useMutation({
    mutationFn: ({ b, attended, result }: { b: Booking; attended: boolean | null; result: AssessmentResult | null }) =>
      apiPatch<Booking>(`/admin/bookings/${b.kind}/${b.id}`, { attended, result }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-event-bookings", ev?.id] });
      toast.success("Saved");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Sheet open={!!ev} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="overflow-y-auto" data-testid="admin-attendees-sheet">
        <SheetHeader>
          <SheetTitle className="font-heading text-forest">{ev?.title}</SheetTitle>
          <SheetDescription>{ev ? format(new Date(ev.start_at), "EEE d MMM yyyy, HH:mm") : ""}</SheetDescription>
        </SheetHeader>
        <ul className="grid gap-2 px-4 pb-6">
          {rows?.length === 0 && <EmptyState>No bookings yet.</EmptyState>}
          {rows?.map((b) => (
            <li key={b.id} className="grid gap-2 rounded-xl border border-tan p-3" data-testid={`admin-attendee-${b.id}`}>
              <div className="text-sm">
                <b className="text-forest">{b.dog_name}</b> · {b.owner_name || b.owner_email}
                <div className="text-xs text-sage">{b.owner_email} · {b.status === "cancelled" ? `Cancelled${b.refunded ? " (refunded)" : ""}` : b.paid ? `Paid £${b.amount_gbp.toFixed(2)}` : "Member (free)"}</div>
              </div>
              {b.status === "confirmed" && (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant={b.attended ? "default" : "outline"} onClick={() => mark.mutate({ b, attended: true, result: b.result })} data-testid={`admin-attended-${b.id}`}>Attended</Button>
                  <Button size="sm" variant={b.attended === false ? "default" : "outline"} onClick={() => mark.mutate({ b, attended: false, result: b.result })} data-testid={`admin-missed-${b.id}`}>Missed</Button>
                  {b.kind === "assessment" && (
                    <>
                      <Button size="sm" variant={b.result === "passed" ? "default" : "outline"} onClick={() => mark.mutate({ b, attended: true, result: "passed" })} data-testid={`admin-result-passed-${b.id}`}>Passed</Button>
                      <Button size="sm" variant={b.result === "not_yet" ? "default" : "outline"} onClick={() => mark.mutate({ b, attended: true, result: "not_yet" })} data-testid={`admin-result-notyet-${b.id}`}>Not yet</Button>
                    </>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      </SheetContent>
    </Sheet>
  );
}

export function AdminEvents() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<WhcEvent | "new" | null>(null);
  const [viewing, setViewing] = useState<WhcEvent | null>(null);
  const { data: events, isError } = useQuery({ queryKey: ["admin-events"], queryFn: () => apiGet<WhcEvent[]>("/admin/events") });
  const { data: waitlist } = useQuery({ queryKey: ["admin-assessment-waitlist"], queryFn: () => apiGet<AssessmentWaitlistRow[]>("/admin/assessment-waitlist") });
  const { data: reports } = useQuery({ queryKey: ["admin-event-reports"], queryFn: () => apiGet<EventReportRow[]>("/admin/event-reports") });
  const dismissReport = useMutation({
    mutationFn: (id: string) => apiPatch<void>(`/admin/event-reports/${id}`, { status: "dismissed" }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ["admin-event-reports"] }); toast.success("Report dismissed"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const cancel = useMutation({
    mutationFn: (id: string) => apiPost<CancelOut>(`/admin/events/${id}/cancel`),
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ["admin-events"] });
      await qc.invalidateQueries({ queryKey: ["events"] });
      toast.success(r.message);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Panel testId="admin-events-panel">
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-forest">Events</h2>
        <Button size="sm" className="ml-auto" onClick={() => setEditing("new")} data-testid="admin-event-add-button">
          <Plus className="size-4" /> New event
        </Button>
      </div>
      {isError && <EmptyState>Events couldn't load.</EmptyState>}
      {events?.length === 0 && <EmptyState testId="admin-events-empty">No events yet. Create your first hill walk or assessment day.</EmptyState>}
      <ul className="grid gap-2">
        {events?.map((e) => (
          <li key={e.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-tan p-3" data-testid={`admin-event-${e.id}`}>
            <div className="min-w-0 flex-1">
              <div className="font-medium text-forest">{e.title} {e.cancelled && <span className="text-xs text-brick">(cancelled)</span>}</div>
              <div className="text-xs text-sage">
                {({ walk: e.source === "community" ? "Community walk" : "Official walk", assessment: "Assessment", workshop: "Workshop" })[e.kind]} · {format(new Date(e.start_at), "dd/MM/yyyy HH:mm")} · {e.capacity - e.spots_left}/{e.capacity} booked{e.skill_name ? ` · ${e.kind === "walk" ? "unlocks" : "for"} ${e.skill_name}` : ""}
              </div>
            </div>
            <Button size="sm" variant="outline" onClick={() => setViewing(e)} data-testid={`admin-event-bookings-${e.id}`}>Bookings</Button>
            {!e.cancelled && (
              <>
                <Button size="sm" variant="outline" onClick={() => setEditing(e)} data-testid={`admin-event-edit-${e.id}`}>Edit</Button>
                <Button size="sm" variant="ghost" className="text-destructive" disabled={cancel.isPending}
                  onClick={() => window.confirm("Cancel this event? Everyone booked is notified and paid bookings are refunded in full.") && cancel.mutate(e.id)}
                  data-testid={`admin-event-cancel-${e.id}`}>Cancel</Button>
              </>
            )}
          </li>
        ))}
      </ul>
      <section className="mt-5 border-t border-tan pt-4" data-testid="admin-assessment-waitlist">
        <h3 className="mb-2 font-heading text-lg text-forest">Assessment waiting list</h3>
        {!waitlist?.length ? <p className="text-sm text-sage">No one is waiting for an assessment date.</p> : (
          <ul className="grid gap-2">
            {waitlist.map((entry) => <li key={entry.id} className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg bg-cream/60 px-3 py-2 text-sm" data-testid={`admin-assessment-waitlist-${entry.id}`}>
              <b className="text-forest">{entry.skill_name}</b><span className="text-sage">· {entry.dog_name} · {entry.owner_name || entry.owner_email} · joined {format(new Date(entry.created_at), "dd/MM/yyyy")}</span>
            </li>)}
          </ul>
        )}
      </section>
      <section className="mt-5 border-t border-tan pt-4" data-testid="admin-event-reports">
        <h3 className="mb-2 font-heading text-lg text-forest">Reported events</h3>
        {!reports?.length ? <p className="text-sm text-sage">No open event reports.</p> : <ul className="grid gap-2">{reports.map((report) => <li key={report.id} className="flex flex-wrap items-start gap-3 rounded-lg border border-tan p-3" data-testid={`admin-event-report-${report.id}`}>
          <div className="min-w-0 flex-1"><b className="text-forest">{report.event_title}</b><p className="text-sm text-sage">{report.reason}{report.details ? ` · ${report.details}` : ""}</p><p className="text-xs text-sage">Reported {format(new Date(report.created_at), "dd/MM/yyyy HH:mm")}</p></div>
          <Button size="sm" variant="outline" disabled={dismissReport.isPending} onClick={() => dismissReport.mutate(report.id)}>Dismiss</Button>
        </li>)}</ul>}
      </section>
      {editing && <EventDialog key={editing === "new" ? "new" : editing.id} ev={editing} onClose={() => setEditing(null)} />}
      <Attendees ev={viewing} onClose={() => setViewing(null)} />
    </Panel>
  );
}
