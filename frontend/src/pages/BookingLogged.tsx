import { lazy, Suspense, useEffect, useState } from "react";
import { AdminFreeButton } from "@/components/AdminShortcut";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { CalendarDays, Clock, List, MapPin, MapPinned, Plus, Users, X } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiGet, apiPost, apiPut, errorMessage } from "@/lib/api";
import { gbp, useActiveDog, useMe } from "@/lib/hooks";
import type { BookOut, Booking as BookingRow, CancelOut, EventIn, EventKind, SkillRef, WhcEvent } from "@/lib/types";
import { cn } from "@/lib/utils";
import { WeatherChip } from "@/components/WeatherChip";
import { confirmTerms } from "@/components/TermsDialog";
import { TERMS_VERSION } from "@/pages/Legal";

const KIND: Record<EventKind, string> = { walk: "Walk", assessment: "Assessment", workshop: "Workshop" };
const EventMap = lazy(() => import("@/components/EventMap"));

interface AssessmentWaitlistStatus { joined: boolean; event_available: boolean }

function AssessmentWaitlistSignup({ skillSlug, skillName, dogs }: { skillSlug: string; skillName: string; dogs: { id: string; name: string }[] }) {
  const qc = useQueryClient();
  const [dogId, setDogId] = useState("");
  const selectedDogId = dogId || dogs[0]?.id || "";
  const key = ["assessment-waitlist", selectedDogId, skillSlug];
  const { data, isLoading, isError } = useQuery({
    queryKey: key,
    queryFn: () => apiGet<AssessmentWaitlistStatus>(`/dogs/${selectedDogId}/skills/${skillSlug}/assessment-waitlist`),
    enabled: !!selectedDogId,
  });
  const join = useMutation({
    mutationFn: () => apiPost<AssessmentWaitlistStatus>(`/dogs/${selectedDogId}/skills/${skillSlug}/assessment-waitlist`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: key });
      toast.success(`${dogs.find((dog) => dog.id === selectedDogId)?.name ?? "Your dog"} added to the ${skillName} assessment waiting list.`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Panel className="border-tan" testId="assessment-waitlist">
      <h3 className="font-heading text-xl text-forest">No {skillName} assessment date yet</h3>
      <p className="mt-1 text-sm text-sage">Join the waiting list and we’ll add an in-app notification when a date is available.</p>
      {dogs.length > 1 && (
        <Select value={selectedDogId} onValueChange={(v: string) => setDogId(v)}>
          <SelectTrigger className="mt-3 w-full max-w-xs" data-testid="assessment-waitlist-dog-select"><SelectValue>{(v) => dogs.find((dog) => dog.id === v)?.name ?? "Choose dog"}</SelectValue></SelectTrigger>
          <SelectContent>{dogs.map((dog) => <SelectItem key={dog.id} value={dog.id}>{dog.name}</SelectItem>)}</SelectContent>
        </Select>
      )}
      {isError && <p className="mt-3 text-sm text-brick">Waiting list status couldn’t load. Please try again.</p>}
      {isLoading ? <div className="mt-3 h-10 w-48 animate-pulse rounded-full bg-cream" /> : data?.joined ? (
        <p className="mt-3 rounded-lg bg-moss-soft p-3 text-sm font-medium text-forest" data-testid="assessment-waitlist-joined">{dogs.find((dog) => dog.id === selectedDogId)?.name ?? "Your dog"} is on the waiting list for {skillName}.</p>
      ) : (
        <Button className="mt-3" disabled={!selectedDogId || join.isPending} onClick={() => join.mutate()} data-testid="assessment-waitlist-join">{join.isPending ? "Joining…" : "Join waiting list"}</Button>
      )}
    </Panel>
  );
}

function EventCard({ ev, memberActive }: { ev: WhcEvent; memberActive: boolean }) {
  const qc = useQueryClient();
  const { dogs, activeDog } = useActiveDog();
  const [dogId, setDogId] = useState(activeDog?.id ?? "");
  const free = ev.member_free && memberActive;
  const book = useMutation({
    mutationFn: async (admin_free: boolean) => ((admin_free || await confirmTerms("booking"))
      ? apiPost<BookOut>(`/events/${ev.id}/book`, { dog_id: dogId, origin_url: window.location.origin, terms_version: TERMS_VERSION, admin_free })
      : null),
    onSuccess: async (r) => {
      if (!r) return;
      if (r.status === "checkout" && r.checkout_url) {
        window.location.href = r.checkout_url;
        return;
      }
      await qc.invalidateQueries({ queryKey: ["events"] });
      await qc.invalidateQueries({ queryKey: ["bookings"] });
      await qc.invalidateQueries({ queryKey: ["overview"] });
      toast.success("You're booked in!");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const already = ev.booked_dog_ids.includes(dogId);
  const names = Object.fromEntries(dogs.map((d) => [d.id, d.name]));
  return (
    <article className="flex flex-col rounded-[14px] border border-tan bg-white p-4" data-testid={`event-booking-card-${ev.id}`}>
      <div className="flex items-start justify-between gap-2">
        <div>
          <span className="text-[11px] font-semibold tracking-[0.1em] text-sage uppercase">{ev.source === "community" ? "Community walk" : ev.kind === "walk" ? "Official walk" : KIND[ev.kind]}</span>
          <h3 className="text-lg font-semibold text-forest">{ev.title}</h3>
        </div>
      </div>
      <ul className="mt-2 grid gap-1 text-sm text-sage">
        <li className="flex items-center gap-1.5"><CalendarDays className="size-3.5" /> {format(new Date(ev.start_at), "EEE d MMM yyyy, HH:mm")}</li>
        <li className="flex items-center gap-1.5"><Clock className="size-3.5" /> {Math.round(ev.duration_min / 6) / 10} hours</li>
        {ev.location && <li className="flex items-center gap-1.5"><MapPin className="size-3.5" /> {ev.location}</li>}
        <li className={cn("flex items-center gap-1.5", ev.spots_left <= 2 && "text-brick")} data-testid={`event-spots-${ev.id}`}>
          <Users className="size-3.5" /> {ev.spots_left === 0 ? "Full" : `${ev.spots_left} place${ev.spots_left === 1 ? "" : "s"} left`}
        </li>
        <li className="flex items-center gap-1.5"><Users className="size-3.5" /> {ev.capacity - ev.spots_left} dogs booked</li>
      </ul>
      <WeatherChip at={ev.start_at} place={ev.location} testId={`event-weather-${ev.id}`} />
      {ev.skill_name && <p className="mt-2 text-sm text-forest">{ev.kind === "walk" ? <>Unlocks <b>{ev.skill_name}</b> for your dog.</> : ev.kind === "assessment" ? <>Assessment for <b>{ev.skill_name}</b>.</> : <>Related training skill: <b>{ev.skill_name}</b>.</>}</p>}
      {ev.description && <p className="mt-2 text-sm text-sage">{ev.description}</p>}
      <div className="mt-auto flex flex-wrap items-center gap-2 pt-4">
        {dogs.length > 1 && (
          <Select value={dogId} onValueChange={(v: string) => setDogId(v)}>
            <SelectTrigger size="sm" className="w-36" data-testid={`event-dog-select-${ev.id}`}>
              <SelectValue>{(v) => names[v as string] ?? "Choose dog"}</SelectValue>
            </SelectTrigger>
            <SelectContent>
              {dogs.map((d) => (
                <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        <Button disabled={!dogId || already || ev.spots_left === 0 || book.isPending || (ev.source === "community" && !memberActive)} onClick={() => book.mutate(false)} data-testid={`event-book-${ev.id}`}>
          {already ? "Booked" : book.isPending ? "Booking…" : ev.source === "community" && !memberActive ? "Members only" : free ? `Book ${names[dogId] ?? ""} free` : `Book & pay ${gbp(ev.price_gbp)}`}
        </Button>
        {!free && !already && ev.spots_left > 0 && (
          <AdminFreeButton label="book free" disabled={!dogId} pending={book.isPending && book.variables} onClick={() => book.mutate(true)} testId={`event-admin-free-book-${ev.id}`} />
        )}
      </div>
    </article>
  );
}

function EventListItem({ ev, onClick, bookedDogs }: { ev: WhcEvent; onClick: () => void; bookedDogs: string[] }) {
  return (
    <button type="button" onClick={onClick} className="grid w-full gap-1 rounded-xl border border-tan bg-white px-3 py-2.5 text-left transition-colors hover:bg-cream/50 focus-visible:outline-2 focus-visible:outline-forest" data-testid={`event-list-item-${ev.id}`}>
      <span className="flex flex-wrap items-center gap-2 font-heading text-lg font-semibold text-forest">
        {ev.title}
        {bookedDogs.length > 0 && <span className="rounded-full bg-[#F6E3A8] px-2.5 py-0.5 font-sans text-xs font-semibold text-[#7A5A12]" data-testid={`event-list-booked-${ev.id}`}>Booked{bookedDogs.length === 1 ? ` · ${bookedDogs[0]}` : ` · ${bookedDogs.length} dogs`}</span>}
        {ev.spots_left <= 0 && <span className="rounded-full bg-gray-100 px-2.5 py-0.5 font-sans text-xs font-semibold text-gray-600">Full</span>}
      </span>
      <span className="text-sm text-brick">{format(new Date(ev.start_at), "EEE d MMM · HH:mm")}</span>
      <span className="truncate text-sm text-sage">{ev.location || "Location to be confirmed"}</span>
      <span className="text-xs text-sage">{ev.spots_left === 0 ? "Fully booked" : `${ev.spots_left} places left`}</span>
    </button>
  );
}

function EventBookingActions({ booking }: { booking: BookingRow }) {
  const qc = useQueryClient();
  const cancel = useMutation({
    mutationFn: () => apiPost<CancelOut>(`/bookings/${booking.kind}/${booking.id}/cancel`),
    onSuccess: async (result) => {
      await qc.invalidateQueries({ queryKey: ["bookings"] });
      await qc.invalidateQueries({ queryKey: ["events"] });
      await qc.invalidateQueries({ queryKey: ["overview"] });
      toast.success(result.message);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
  const refundable = booking.paid && new Date(booking.start_at).getTime() - Date.now() >= 48 * 3600_000;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-tan bg-white p-3" data-testid={`event-booking-actions-${booking.id}`}>
      <span className="min-w-0 flex-1 text-sm font-medium text-forest">{booking.dog_name} is booked</span>
      <Link to={`/explore/packing?booking=${booking.id}`} className="inline-flex min-h-9 items-center rounded-full border border-tan px-3 text-sm font-semibold text-forest hover:bg-cream" data-testid={`event-packing-${booking.id}`}>Packing list</Link>
      <Button variant="outline" disabled={cancel.isPending} onClick={() => {
        const message = booking.paid && !refundable
          ? "It's less than 48 hours before the event, so this booking won't be refunded. Cancel anyway?"
          : booking.paid ? "Cancel this booking and request a refund?"
          : "Cancel this booking?";
        if (window.confirm(message)) cancel.mutate();
      }} data-testid={`event-cancel-${booking.id}`}>
        {cancel.isPending ? "Cancelling…" : "Cancel booking"}
      </Button>
    </div>
  );
}

function EventDetails({ ev, open, onClose, memberActive, bookings, onManage, onCancel }: { ev: WhcEvent | null; open: boolean; onClose: () => void; memberActive: boolean; bookings: BookingRow[]; onManage: (ev: WhcEvent) => void; onCancel: (ev: WhcEvent) => void }) {
  const report = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => apiPost(`/events/${id}/report`, { reason }),
    onSuccess: () => toast.success("Thanks. The event has been reported for review."),
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Sheet open={open && !!ev} onOpenChange={(value) => !value && onClose()}>
      <SheetContent side="bottom" showCloseButton={false} className="!top-0 !bottom-auto !h-dvh !max-h-dvh !w-full !max-w-none !rounded-none !border-0 overflow-y-auto bg-canvas p-0" data-testid="booking-event-details">
        <SheetHeader className="sticky top-0 z-20 border-b border-tan bg-canvas px-5 pt-7 pb-5 sm:px-8 sm:pt-10">
          <SheetClose render={<Button variant="outline" className="absolute top-3 right-4 z-10 h-11 gap-2 border-2 border-forest bg-white px-4 text-forest shadow-md hover:bg-cream" aria-label="Close event details" data-testid="booking-event-details-close" />}>
            <X className="size-5" aria-hidden="true" /> Close
          </SheetClose>
          <span className="w-fit rounded-full border border-brick/50 px-3 py-1 text-xs font-semibold text-brick">{ev ? KIND[ev.kind] : "Event"}</span>
          <SheetTitle className="pr-24 font-heading text-3xl text-brick sm:text-4xl">{ev?.title}</SheetTitle>
          <SheetDescription>Event details and booking</SheetDescription>
        </SheetHeader>
        {ev && (
          <div className="mx-auto grid w-full max-w-3xl gap-5 p-5 sm:p-8">
            <dl className="grid gap-5">
              <div><dt className="font-heading text-lg text-brick">When</dt><dd className="mt-1 text-lg text-forest">{format(new Date(ev.start_at), "EEE d MMM · HH:mm")} – {format(new Date(new Date(ev.start_at).getTime() + ev.duration_min * 60_000), "HH:mm")}</dd></div>
              <div><dt className="font-heading text-lg text-brick">Location</dt><dd className="mt-1 text-lg text-forest">{ev.location || "Location to be confirmed"}</dd></div>
              {ev.description && <div><dt className="font-heading text-lg text-brick">About</dt><dd className="mt-1 whitespace-pre-line text-forest">{ev.description}</dd></div>}
              <div><dt className="font-heading text-lg text-brick">Host</dt><dd className="mt-1 text-forest">{ev.source === "community" ? "Community member" : "Wild Hound Club"}</dd></div>
              <div><dt className="font-heading text-lg text-brick">Cost</dt><dd className="mt-1 text-forest">{ev.source === "community" ? "Free for members" : ev.member_free && memberActive ? "Included with membership" : gbp(ev.price_gbp)}</dd></div>
              {ev.distance_km != null && <div><dt className="font-heading text-lg text-brick">Distance</dt><dd className="mt-1 text-forest">{ev.distance_km} km{ev.difficulty ? ` · ${ev.difficulty}` : ""}</dd></div>}
              {ev.dog_suitability && <div><dt className="font-heading text-lg text-brick">Dog suitability</dt><dd className="mt-1 text-forest">{ev.dog_suitability}</dd></div>}
              {ev.lead_requirements && <div><dt className="font-heading text-lg text-brick">Lead requirements</dt><dd className="mt-1 text-forest">{ev.lead_requirements}</dd></div>}
              <div><dt className="font-heading text-lg text-brick">Attendees</dt><dd className="mt-1 text-forest">{ev.capacity - ev.spots_left} dogs booked · {ev.spots_left === 0 ? "Fully booked" : `${ev.spots_left} places left`}</dd></div>
            </dl>
            {bookings.filter((booking) => booking.event_id === ev.id && booking.status === "confirmed").map((booking) => (
              <EventBookingActions key={booking.id} booking={booking} />
            ))}
            {ev.can_manage && <div className="flex gap-2"><Button variant="outline" onClick={() => onManage(ev)}>Edit walk</Button><Button variant="outline" className="text-destructive" onClick={() => {
              if (window.confirm("Cancel this walk? Everyone who joined will be notified.")) onCancel(ev);
            }}>Cancel walk</Button></div>}
            {!ev.can_manage && <Button variant="ghost" className="w-fit text-sage" disabled={report.isPending} onClick={() => {
              const reason = window.prompt("Why are you reporting this event? (for example: inaccurate details or safety concern)");
              if (reason?.trim()) report.mutate({ id: ev.id, reason: reason.trim() });
            }}>Report event</Button>}
            <EventCard ev={ev} memberActive={memberActive} />
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

function CommunityWalkDialog({ ev, onClose }: { ev: WhcEvent | "new"; onClose: () => void }) {
  const qc = useQueryClient();
  const editing = ev !== "new" ? ev : null;
  const [f, setF] = useState<EventIn>(() => editing ? {
    kind: "walk", title: editing.title, description: editing.description, location: editing.location,
    lat: editing.lat, lng: editing.lng, start_at: format(new Date(editing.start_at), "yyyy-MM-dd'T'HH:mm"),
    duration_min: editing.duration_min, capacity: editing.capacity, skill_slug: null, distance_km: editing.distance_km,
    difficulty: editing.difficulty, dog_suitability: editing.dog_suitability, lead_requirements: editing.lead_requirements,
  } : { kind: "walk", title: "", description: "", location: "", lat: null, lng: null, start_at: "", duration_min: 90, capacity: 8,
    skill_slug: null, distance_km: null, difficulty: "Easy", dog_suitability: "", lead_requirements: "" });
  const [findingPin, setFindingPin] = useState(false);
  const [locationQuery, setLocationQuery] = useState("");
  const [settledLocationQuery, setSettledLocationQuery] = useState("");
  const [locationSuggestionsOpen, setLocationSuggestionsOpen] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettledLocationQuery(locationQuery.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [locationQuery]);
  const locationSuggestions = useQuery({
    queryKey: ["community-location-suggestions", settledLocationQuery],
    queryFn: () => apiGet<{ name: string; lat: number; lng: number }[]>(`/events/locations?q=${encodeURIComponent(settledLocationQuery)}`),
    enabled: locationSuggestionsOpen && settledLocationQuery.length >= 3,
    staleTime: 60_000,
  });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, start_at: new Date(f.start_at).toISOString() };
      return editing ? apiPut<WhcEvent>(`/community/events/${editing.id}`, body) : apiPost<WhcEvent>("/community/events", body);
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["events"] });
      toast.success(editing ? "Walk updated. Attendees have been notified." : "Community walk published.");
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const set = <K extends keyof EventIn,>(key: K, value: EventIn[K]) => setF((prev) => ({ ...prev, [key]: value }));
  const findPin = async () => {
    if (!f.location.trim()) return;
    setFindingPin(true);
    try {
      const result = await apiGet<{ name: string; lat: number; lng: number } | null>(`/events/geocode?q=${encodeURIComponent(f.location)}`);
      if (result) {
        setF((prev) => ({ ...prev, location: result.name, lat: result.lat, lng: result.lng }));
        setLocationQuery(result.name);
        setLocationSuggestionsOpen(false);
        toast.success("Map pin set for this meeting location.");
      }
      else toast.error("Couldn't find that place. Try adding a town or postcode.");
    } catch (e) { toast.error(errorMessage(e)); } finally { setFindingPin(false); }
  };
  return <Dialog open onOpenChange={(open) => !open && onClose()}>
    <DialogContent className="max-h-[90dvh] overflow-y-auto">
      <DialogHeader><DialogTitle className="font-heading text-xl text-forest">{editing ? "Edit community walk" : "Organise a community walk"}</DialogTitle></DialogHeader>
      <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); if (!f.title.trim() || !f.location.trim() || !f.start_at) { toast.error("Add a walk name, meeting location, and date and time before publishing."); return; } save.mutate(); }}>
        <div className="grid gap-1.5"><Label htmlFor="community-title">Walk name</Label><Input id="community-title" maxLength={120} value={f.title} onChange={(e) => set("title", e.target.value)} required /></div>
        <div className="grid gap-1.5"><Label htmlFor="community-location">Meeting location</Label><div className="relative flex gap-2"><Input id="community-location" role="combobox" aria-autocomplete="list" aria-expanded={locationSuggestionsOpen && (locationSuggestions.data?.length ?? 0) > 0} aria-controls="community-location-suggestions" maxLength={200} autoComplete="off" placeholder="Search a place, postcode, Maps link or coordinates" value={f.location} onFocus={() => { setLocationQuery(f.location); setLocationSuggestionsOpen(true); }} onBlur={() => window.setTimeout(() => setLocationSuggestionsOpen(false), 150)} onChange={(e) => { const value = e.target.value; setF({ ...f, location: value, lat: null, lng: null }); setLocationQuery(value); setLocationSuggestionsOpen(true); }} required /><Button type="button" variant="outline" onClick={() => void findPin()} disabled={!f.location.trim() || findingPin}>{findingPin ? "Finding…" : f.lat != null && f.lng != null ? "Update map pin" : "Set map pin"}</Button>{locationSuggestionsOpen && settledLocationQuery.length >= 3 && <div id="community-location-suggestions" role="listbox" className="absolute top-full left-0 z-30 mt-1 max-h-56 w-full overflow-y-auto rounded-xl border border-tan bg-white p-1 shadow-lg">{locationSuggestions.isFetching ? <p className="px-3 py-2 text-sm text-sage">Searching places…</p> : locationSuggestions.isError ? <p className="px-3 py-2 text-sm text-sage">{errorMessage(locationSuggestions.error)}</p> : locationSuggestions.data?.length ? locationSuggestions.data.map((place) => <button key={`${place.lat}:${place.lng}`} type="button" role="option" aria-selected={false} onMouseDown={(event) => event.preventDefault()} onClick={() => { setF((prev) => ({ ...prev, location: place.name, lat: place.lat, lng: place.lng })); setLocationQuery(place.name); setLocationSuggestionsOpen(false); toast.success("Map pin set for this meeting location."); }} className="block w-full rounded-lg px-3 py-2 text-left text-sm text-forest hover:bg-cream focus-visible:bg-cream">{place.name}</button>) : <p className="px-3 py-2 text-sm text-sage">No matches. Try a nearby town or postcode.</p>}</div>}</div><p className="text-xs text-sage">Choose a suggestion, paste a Google Maps link, or enter latitude, longitude (for example, 55.9533, -3.1883).</p>{f.lat != null && f.lng != null && <span className="text-xs text-sage" role="status">Map pin set ({f.lat.toFixed(4)}, {f.lng.toFixed(4)})</span>}</div>
        <div className="grid grid-cols-2 gap-3"><div className="grid gap-1.5"><Label htmlFor="community-start">Date and time</Label><Input id="community-start" type="datetime-local" value={f.start_at} onChange={(e) => set("start_at", e.target.value)} required /></div><div className="grid gap-1.5"><Label htmlFor="community-capacity">Maximum dogs</Label><Input id="community-capacity" type="number" min={1} max={200} value={f.capacity} onChange={(e) => set("capacity", Number(e.target.value))} /></div></div>
        <div className="grid grid-cols-2 gap-3"><div className="grid gap-1.5"><Label htmlFor="community-distance">Distance (km)</Label><Input id="community-distance" type="number" min="0.1" max="100" step="0.1" value={f.distance_km ?? ""} onChange={(e) => set("distance_km", e.target.value ? Number(e.target.value) : null)} /></div><div className="grid gap-1.5"><Label htmlFor="community-difficulty">Difficulty</Label><Input id="community-difficulty" maxLength={40} value={f.difficulty ?? ""} onChange={(e) => set("difficulty", e.target.value)} placeholder="Easy, moderate…" /></div></div>
        <div className="grid grid-cols-2 gap-3"><div className="grid gap-1.5"><Label htmlFor="community-duration">Expected duration (minutes)</Label><Input id="community-duration" type="number" min={15} max={720} value={f.duration_min} onChange={(e) => set("duration_min", Number(e.target.value))} /></div><div className="grid gap-1.5"><Label htmlFor="community-dogs">Dog suitability</Label><Input id="community-dogs" maxLength={500} value={f.dog_suitability ?? ""} onChange={(e) => set("dog_suitability", e.target.value)} placeholder="Age, fitness, temperament…" /></div></div>
        <div className="grid gap-1.5"><Label htmlFor="community-leads">Lead requirements</Label><Input id="community-leads" maxLength={500} value={f.lead_requirements ?? ""} onChange={(e) => set("lead_requirements", e.target.value)} placeholder="For example, dogs on lead near livestock" /></div>
        <div className="grid gap-1.5"><Label htmlFor="community-desc">Details</Label><Input id="community-desc" maxLength={2000} value={f.description} onChange={(e) => set("description", e.target.value)} /></div>
        <p className="text-sm text-sage">Community walks are free to join. Your membership lets you organise them for the community.</p>
        <DialogFooter><Button type="button" variant="outline" onClick={onClose}>Close</Button><Button type="submit" disabled={save.isPending}>{save.isPending ? "Saving…" : editing ? "Save changes" : "Publish walk"}</Button></DialogFooter>
      </form>
    </DialogContent>
  </Dialog>;
}

export function Booking() {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const { dogs } = useActiveDog();
  const [searchParams] = useSearchParams();
  const requestedKind = searchParams.get("kind");
  const [kindFilter, setKindFilter] = useState<EventKind | "all">(requestedKind === "assessment" ? "assessment" : "all");
  const [sourceFilter, setSourceFilter] = useState<"all" | "official" | "community">("all");
  const skillFilter = requestedKind === "assessment" ? searchParams.get("skill") : null;
  const [view, setView] = useState<"map" | "list">("map");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detailsId, setDetailsId] = useState<string | null>(null);
  const { data: events, isError, isLoading } = useQuery({ queryKey: ["events"], queryFn: () => apiGet<WhcEvent[]>("/events") });
  const { data: skills } = useQuery({ queryKey: ["skills"], queryFn: () => apiGet<SkillRef[]>("/skills"), enabled: !!skillFilter });
  const { data: bookings } = useQuery({ queryKey: ["bookings"], queryFn: () => apiGet<BookingRow[]>("/bookings") });
  const confirmedBookings = (bookings ?? []).filter((booking) => booking.status === "confirmed");
  const bookedEventIds = [...new Set(confirmedBookings.map((booking) => booking.event_id))];
  const memberActive = me?.membership_status === "active";
  const [editingCommunity, setEditingCommunity] = useState<WhcEvent | "new" | null>(null);
  const cancelCommunity = useMutation({
    mutationFn: (ev: WhcEvent) => apiPost<CancelOut>(`/community/events/${ev.id}/cancel`),
    onSuccess: async (result) => { await qc.invalidateQueries({ queryKey: ["events"] }); await qc.invalidateQueries({ queryKey: ["bookings"] }); toast.success(result.message); setDetailsId(null); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const shown = (events ?? []).filter((e) => (kindFilter === "all" || e.kind === kindFilter) && (sourceFilter === "all" || e.source === sourceFilter) && (!skillFilter || e.skill_slug === skillFilter));
  const requestedSkill = skills?.find((skill) => skill.slug === skillFilter);
  const selected = shown.find((event) => event.id === selectedId) ?? null;
  const detailEvent = shown.find((event) => event.id === detailsId) ?? null;
  return (
    <div>
      <PageHeader title={skillFilter ? `${requestedSkill?.name ?? "Skill"} assessment` : "Events"} />
      <section className="mb-5" data-testid="booking-available">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <h2 className="font-heading text-xl text-forest sm:text-2xl">Upcoming events</h2>
          <div className="flex flex-wrap gap-1 rounded-full border border-tan bg-white p-1" role="group" aria-label="Filter events by type">
            {([["all", "All"], ["walk", "Walks"], ["assessment", "Assessments"], ["workshop", "Workshops"]] as const).map(([value, label]) => <button key={value} type="button" onClick={() => setKindFilter(value)} aria-pressed={kindFilter === value} className={cn("rounded-full px-3 py-1.5 text-sm font-semibold", kindFilter === value ? "bg-forest text-cream" : "text-sage hover:text-forest")}>{label}</button>)}
          </div>
          <div className="flex gap-1 rounded-full border border-tan bg-white p-1" role="group" aria-label="Filter events by organiser">
            {([["all", "All hosts"], ["official", "Official"], ["community", "Community"]] as const).map(([value, label]) => <button key={value} type="button" onClick={() => setSourceFilter(value)} aria-pressed={sourceFilter === value} className={cn("rounded-full px-3 py-1.5 text-sm font-semibold", sourceFilter === value ? "bg-forest text-cream" : "text-sage hover:text-forest")}>{label}</button>)}
          </div>
          {memberActive && <Button size="sm" className="ml-auto" onClick={() => setEditingCommunity("new")}><Plus className="size-4" /> Organise a walk</Button>}
          <div className="ml-auto flex rounded-full border border-tan bg-white p-1" role="group" aria-label="Event view">
            <button type="button" onClick={() => setView("map")} aria-pressed={view === "map"} className={cn("flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-semibold", view === "map" ? "bg-forest text-cream" : "text-sage hover:text-forest")} data-testid="booking-view-map"><MapPinned className="size-4" /> Map</button>
            <button type="button" onClick={() => setView("list")} aria-pressed={view === "list"} className={cn("flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-semibold", view === "list" ? "bg-forest text-cream" : "text-sage hover:text-forest")} data-testid="booking-view-list"><List className="size-4" /> List view</button>
          </div>
        </div>
        {dogs.length === 0 && <EmptyState>Add a dog to book an event.</EmptyState>}
        {isLoading && <div className="h-40 animate-pulse rounded-xl bg-cream" />}
        {isError && <EmptyState>Events couldn't load. Please try again shortly.</EmptyState>}
        {events && shown.length === 0 && skillFilter && requestedSkill && dogs.length > 0 && <AssessmentWaitlistSignup skillSlug={skillFilter} skillName={requestedSkill.name} dogs={dogs} />}
        {events && skills && skillFilter && !requestedSkill && <EmptyState testId="booking-skill-not-found">That skill couldn’t be found.</EmptyState>}
        {events && shown.length === 0 && !skillFilter && <EmptyState testId="booking-none">No upcoming events match these filters.</EmptyState>}
        {events && shown.length > 0 && view === "map" && (
          <div className="relative">
            <Suspense fallback={<div className="h-[min(68vh,620px)] min-h-[340px] animate-pulse rounded-[24px] bg-cream" />}>
              <EventMap events={shown} bookedEventIds={bookedEventIds} selectedId={selected?.id ?? null} onSelect={(id) => { setSelectedId(id); setDetailsId(id); }} />
            </Suspense>
            <div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-xs text-sage">
              <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#167D8D]" /> Official walk</span>
              <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#2F855A]" /> Community walk</span>
              <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#C2410C]" /> Assessment</span>
              <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#7C3AED]" /> Workshop</span>
              <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#D4A72C]" /> You’re booked</span>
              <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#6B7280]" /> Full</span>
            </div>
          </div>
        )}
        {events && shown.length > 0 && view === "list" && (
          <div className="fixed inset-x-3 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-20 mx-auto grid max-h-[38dvh] max-w-[680px] gap-2 overflow-y-auto rounded-2xl border border-tan bg-canvas/95 p-3 shadow-xl backdrop-blur-sm md:bottom-6" data-testid="booking-event-list">
            <h3 className="px-1 font-heading text-lg text-forest">{kindFilter === "all" ? "Upcoming events" : `Upcoming ${kindFilter === "walk" ? "walks" : `${kindFilter}s`}`}</h3>
            {shown.map((event) => <EventListItem key={event.id} ev={event} bookedDogs={confirmedBookings.filter((booking) => booking.event_id === event.id).map((booking) => booking.dog_name)} onClick={() => setDetailsId(event.id)} />)}
          </div>
        )}
        <EventDetails ev={detailEvent} open={!!detailEvent} memberActive={memberActive} bookings={bookings ?? []} onManage={(ev) => setEditingCommunity(ev)} onCancel={(ev) => cancelCommunity.mutate(ev)} onClose={() => { setDetailsId(null); setSelectedId(null); }} />
        {editingCommunity && <CommunityWalkDialog ev={editingCommunity} onClose={() => setEditingCommunity(null)} />}
      </section>
    </div>
  );
}
