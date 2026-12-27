import { lazy, Suspense, useState } from "react";
import { AdminFreeButton } from "@/components/AdminShortcut";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { Backpack, CalendarDays, Clock, List, MapPin, MapPinned, Users } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiGet, apiPost, errorMessage } from "@/lib/api";
import { gbp, useActiveDog, useMe } from "@/lib/hooks";
import type { BookOut, Booking as BookingRow, CancelOut, EventKind, SkillRef, WhcEvent } from "@/lib/types";
import { cn } from "@/lib/utils";
import { WeatherChip } from "@/components/WeatherChip";
import { confirmTerms } from "@/components/TermsDialog";
import { TERMS_VERSION } from "@/pages/Legal";

const KIND: Record<EventKind, string> = { walk: "Hill walk", assessment: "Assessment day" };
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
          <span className="text-[11px] font-semibold tracking-[0.1em] text-sage uppercase">{KIND[ev.kind]}</span>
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
      {ev.skill_name && <p className="mt-2 text-sm text-forest">{ev.kind === "walk" ? <>Unlocks <b>{ev.skill_name}</b> for your dog.</> : <>Assessment for <b>{ev.skill_name}</b>.</>}</p>}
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
        <Button disabled={!dogId || already || ev.spots_left === 0 || book.isPending} onClick={() => book.mutate(false)} data-testid={`event-book-${ev.id}`}>
          {already ? "Booked" : book.isPending ? "Booking…" : free ? `Book ${names[dogId] ?? ""} free` : `Book & pay ${gbp(ev.price_gbp)}`}
        </Button>
        {!free && !already && ev.spots_left > 0 && (
          <AdminFreeButton label="book free" disabled={!dogId} pending={book.isPending && book.variables} onClick={() => book.mutate(true)} testId={`event-admin-free-book-${ev.id}`} />
        )}
      </div>
    </article>
  );
}

function EventListItem({ ev, onClick }: { ev: WhcEvent; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="grid w-full gap-1 rounded-xl border border-tan bg-white px-3 py-2.5 text-left transition-colors hover:bg-cream/50 focus-visible:outline-2 focus-visible:outline-forest" data-testid={`event-list-item-${ev.id}`}>
      <span className="font-heading text-lg font-semibold text-forest">{ev.title}</span>
      <span className="text-sm text-brick">{format(new Date(ev.start_at), "EEE d MMM · HH:mm")}</span>
      <span className="truncate text-sm text-sage">{ev.location || "Location to be confirmed"}</span>
      <span className="text-xs text-sage">{ev.spots_left === 0 ? "Fully booked" : `${ev.spots_left} places left`}</span>
    </button>
  );
}

function EventDetails({ ev, open, onClose, memberActive }: { ev: WhcEvent | null; open: boolean; onClose: () => void; memberActive: boolean }) {
  return (
    <Sheet open={open && !!ev} onOpenChange={(value) => !value && onClose()}>
      <SheetContent side="bottom" className="!top-0 !bottom-auto !h-dvh !max-h-dvh !w-full !max-w-none !rounded-none !border-0 overflow-y-auto bg-canvas p-0" data-testid="booking-event-details">
        <SheetHeader className="border-b border-tan px-5 pt-7 pb-5 sm:px-8 sm:pt-10">
          <span className="w-fit rounded-full border border-brick/50 px-3 py-1 text-xs font-semibold text-brick">{ev ? KIND[ev.kind] : "Event"}</span>
          <SheetTitle className="pr-10 font-heading text-3xl text-brick sm:text-4xl">{ev?.title}</SheetTitle>
          <SheetDescription>Event details and booking</SheetDescription>
        </SheetHeader>
        {ev && (
          <div className="mx-auto grid w-full max-w-3xl gap-5 p-5 sm:p-8">
            <dl className="grid gap-5">
              <div><dt className="font-heading text-lg text-brick">When</dt><dd className="mt-1 text-lg text-forest">{format(new Date(ev.start_at), "EEE d MMM · HH:mm")} – {format(new Date(new Date(ev.start_at).getTime() + ev.duration_min * 60_000), "HH:mm")}</dd></div>
              <div><dt className="font-heading text-lg text-brick">Location</dt><dd className="mt-1 text-lg text-forest">{ev.location || "Location to be confirmed"}</dd></div>
              {ev.description && <div><dt className="font-heading text-lg text-brick">About</dt><dd className="mt-1 whitespace-pre-line text-forest">{ev.description}</dd></div>}
              <div><dt className="font-heading text-lg text-brick">Host</dt><dd className="mt-1 text-forest">Wild Hound Club</dd></div>
              <div><dt className="font-heading text-lg text-brick">Cost</dt><dd className="mt-1 text-forest">{ev.member_free && memberActive ? "Free for members" : gbp(ev.price_gbp)}</dd></div>
              <div><dt className="font-heading text-lg text-brick">Attendees</dt><dd className="mt-1 text-forest">{ev.capacity - ev.spots_left} dogs booked · {ev.spots_left === 0 ? "Fully booked" : `${ev.spots_left} places left`}</dd></div>
            </dl>
            <EventCard ev={ev} memberActive={memberActive} />
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

function BookingItem({ b }: { b: BookingRow }) {
  const qc = useQueryClient();
  const upcoming = b.status === "confirmed" && new Date(b.start_at) > new Date();
  const hoursAway = (new Date(b.start_at).getTime() - Date.now()) / 3600_000;
  const soon = upcoming && hoursAway <= 36;
  const refundable = b.paid && new Date(b.start_at).getTime() - Date.now() >= 48 * 3600_000;
  const cancel = useMutation({
    mutationFn: () => apiPost<CancelOut>(`/bookings/${b.kind}/${b.id}/cancel`),
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ["bookings"] });
      await qc.invalidateQueries({ queryKey: ["events"] });
      await qc.invalidateQueries({ queryKey: ["overview"] });
      toast.success(r.message);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const status = b.status === "cancelled" ? (b.event_cancelled ? "Event cancelled" : "Cancelled") + (b.refunded ? " · refunded" : "")
    : b.kind === "assessment" && b.result ? (b.result === "passed" ? "Passed" : "Not yet — keep practising")
    : b.attended ? "Attended" : b.attended === false ? "Missed" : upcoming ? "Confirmed" : "Completed";
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-xl border border-tan px-3 py-2.5" data-testid={`booking-${b.id}`}>
      <div className="min-w-0 flex-1">
        <div className="font-medium text-forest">{b.event_title} · {b.dog_name}</div>
        <div className="text-xs text-sage">{KIND[b.kind]} · {format(new Date(b.start_at), "d MMM yyyy, HH:mm")}{b.location ? ` · ${b.location}` : ""}</div>
      </div>
      <span className="rounded-full bg-cream px-2.5 py-0.5 text-xs font-semibold text-forest" data-testid={`booking-status-${b.id}`}>{status}</span>
      {upcoming && (
        <Link to={`/explore/packing?booking=${b.id}`} className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm font-medium transition-[background-color,transform] active:scale-95",
          soon ? "border-honey/40 bg-honey-soft text-honey" : "border-tan text-forest hover:bg-cream/60")} data-testid={`booking-packing-${b.id}`}>
          <Backpack className="size-4" /> {soon ? "Tick off your kit tonight" : "Packing list"}
        </Link>
      )}
      {upcoming && (
        <Button
          size="sm"
          variant="outline"
          disabled={cancel.isPending}
          onClick={() => {
            if (window.confirm(b.paid && !refundable ? "It's less than 48 hours before the start, so this won't be refunded. Cancel anyway?" : "Cancel this booking?")) cancel.mutate();
          }}
          data-testid={`booking-cancel-${b.id}`}
        >
          Cancel{b.paid ? (refundable ? " & refund" : "") : ""}
        </Button>
      )}
    </li>
  );
}

export function Booking() {
  const { data: me } = useMe();
  const { dogs } = useActiveDog();
  const [searchParams] = useSearchParams();
  const requestedKind = searchParams.get("kind");
  const kind: EventKind = requestedKind === "assessment" ? "assessment" : "walk";
  const skillFilter = kind === "assessment" ? searchParams.get("skill") : null;
  const [view, setView] = useState<"map" | "list">("map");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detailsId, setDetailsId] = useState<string | null>(null);
  const { data: events, isError, isLoading } = useQuery({ queryKey: ["events"], queryFn: () => apiGet<WhcEvent[]>("/events") });
  const { data: skills } = useQuery({ queryKey: ["skills"], queryFn: () => apiGet<SkillRef[]>("/skills"), enabled: !!skillFilter });
  const { data: bookings } = useQuery({ queryKey: ["bookings"], queryFn: () => apiGet<BookingRow[]>("/bookings") });
  const memberActive = me?.membership_status === "active";
  const now = new Date();
  const upcoming = (bookings ?? []).filter((b) => b.status === "confirmed" && new Date(b.start_at) > now);
  const past = (bookings ?? []).filter((b) => !(b.status === "confirmed" && new Date(b.start_at) > now)).reverse();
  const shown = (events ?? []).filter((e) => e.kind === kind && (!skillFilter || e.skill_slug === skillFilter));
  const requestedSkill = skills?.find((skill) => skill.slug === skillFilter);
  const selected = shown.find((event) => event.id === selectedId) ?? null;
  const detailEvent = shown.find((event) => event.id === detailsId) ?? null;
  return (
    <div>
      <PageHeader title={kind === "assessment" ? `${requestedSkill?.name ?? "Skill"} assessment` : "Walks"} />
      <section className="mb-5" data-testid="booking-available">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <h2 className="font-heading text-xl text-forest sm:text-2xl">{kind === "assessment" ? "In-person assessment" : "Upcoming walks"}</h2>
          <div className="ml-auto flex rounded-full border border-tan bg-white p-1" role="group" aria-label="Event view">
            <button type="button" onClick={() => setView("map")} aria-pressed={view === "map"} className={cn("flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-semibold", view === "map" ? "bg-forest text-cream" : "text-sage hover:text-forest")} data-testid="booking-view-map"><MapPinned className="size-4" /> Map</button>
            <button type="button" onClick={() => setView("list")} aria-pressed={view === "list"} className={cn("flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-semibold", view === "list" ? "bg-forest text-cream" : "text-sage hover:text-forest")} data-testid="booking-view-list"><List className="size-4" /> List view</button>
          </div>
        </div>
        {dogs.length === 0 && <EmptyState>Add a dog to book a walk.</EmptyState>}
        {isLoading && <div className="h-40 animate-pulse rounded-xl bg-cream" />}
        {isError && <EmptyState>Events couldn't load. Please try again shortly.</EmptyState>}
        {events && shown.length === 0 && skillFilter && requestedSkill && dogs.length > 0 && <AssessmentWaitlistSignup skillSlug={skillFilter} skillName={requestedSkill.name} dogs={dogs} />}
        {events && skills && skillFilter && !requestedSkill && <EmptyState testId="booking-skill-not-found">That skill couldn’t be found.</EmptyState>}
        {events && shown.length === 0 && !skillFilter && <EmptyState testId="booking-none">No upcoming {kind === "walk" ? "walks" : "assessments"} available right now.</EmptyState>}
        {dogs.length > 0 && events && shown.length > 0 && view === "map" && (
          <div className="relative">
            <Suspense fallback={<div className="h-[min(68vh,620px)] min-h-[340px] animate-pulse rounded-[24px] bg-cream" />}>
              <EventMap events={shown} selectedId={selected?.id ?? null} onSelect={(id) => { setSelectedId(id); setDetailsId(id); }} />
            </Suspense>
            <div className="mt-3 flex flex-wrap gap-4 text-xs text-sage"><span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#167D8D]" /> {kind === "walk" ? "Walk" : "Assessment"}</span></div>
          </div>
        )}
        {dogs.length > 0 && events && shown.length > 0 && view === "list" && (
          <div className="fixed inset-x-3 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-20 mx-auto grid max-h-[38dvh] max-w-[680px] gap-2 overflow-y-auto rounded-2xl border border-tan bg-canvas/95 p-3 shadow-xl backdrop-blur-sm md:bottom-6" data-testid="booking-event-list">
            <h3 className="px-1 font-heading text-lg text-forest">{kind === "walk" ? "Upcoming walks" : "Assessment dates"}</h3>
            {shown.map((event) => <EventListItem key={event.id} ev={event} onClick={() => setDetailsId(event.id)} />)}
          </div>
        )}
        <EventDetails ev={detailEvent} open={!!detailEvent} memberActive={memberActive} onClose={() => { setDetailsId(null); setSelectedId(null); }} />
      </section>
      <Panel title="Your Upcoming Bookings" testId="booking-upcoming">
        {upcoming.length === 0 ? <EmptyState>You are not booked into any upcoming events yet.</EmptyState> : <ul className="grid gap-2">{upcoming.map((b) => <BookingItem key={b.id} b={b} />)}</ul>}
      </Panel>
      <Panel className="mt-5" title="Past & Completed" testId="booking-past">
        {past.length === 0 ? <EmptyState>Your past walks and assessments will appear here.</EmptyState> : <ul className="grid gap-2">{past.map((b) => <BookingItem key={b.id} b={b} />)}</ul>}
      </Panel>
    </div>
  );
}
