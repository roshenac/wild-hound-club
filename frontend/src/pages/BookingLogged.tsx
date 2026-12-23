import { useState } from "react";
import { EventCalendar } from "@/components/EventCalendar";
import { AdminFreeButton } from "@/components/AdminShortcut";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { Backpack, CalendarDays, Clock, MapPin, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiGet, apiPost, errorMessage } from "@/lib/api";
import { gbp, useActiveDog, useConfig, useMe } from "@/lib/hooks";
import type { BookOut, Booking as BookingRow, CancelOut, EventKind, WhcEvent } from "@/lib/types";
import { cn } from "@/lib/utils";
import { WeatherChip } from "@/components/WeatherChip";
import { confirmTerms } from "@/components/TermsDialog";
import { TERMS_VERSION } from "@/pages/Legal";

const KIND: Record<EventKind, string> = { walk: "Hill walk", assessment: "Assessment day" };
const ALL = "__all__";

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
    <article className="flex flex-col rounded-[14px] border border-tan bg-white p-4" data-testid={`event-card-${ev.id}`}>
      <div className="flex items-start justify-between gap-2">
        <div>
          <span className="text-[11px] font-semibold tracking-[0.1em] text-sage uppercase">{KIND[ev.kind]}</span>
          <h3 className="text-lg font-semibold text-forest">{ev.title}</h3>
        </div>
        <span className="font-serif-num text-lg text-forest" data-testid={`event-price-${ev.id}`}>{free ? "Free" : gbp(ev.price_gbp)}</span>
      </div>
      <ul className="mt-2 grid gap-1 text-sm text-sage">
        <li className="flex items-center gap-1.5"><CalendarDays className="size-3.5" /> {format(new Date(ev.start_at), "EEE d MMM yyyy, HH:mm")}</li>
        <li className="flex items-center gap-1.5"><Clock className="size-3.5" /> {Math.round(ev.duration_min / 6) / 10} hours</li>
        {ev.location && <li className="flex items-center gap-1.5"><MapPin className="size-3.5" /> {ev.location}</li>}
        <li className={cn("flex items-center gap-1.5", ev.spots_left <= 2 && "text-brick")} data-testid={`event-spots-${ev.id}`}>
          <Users className="size-3.5" /> {ev.spots_left === 0 ? "Full" : `${ev.spots_left} place${ev.spots_left === 1 ? "" : "s"} left`}
        </li>
      </ul>
      <WeatherChip at={ev.start_at} place={ev.location} testId={`event-weather-${ev.id}`} />
      {ev.skill_name && <p className="mt-2 text-sm text-forest">Unlocks <b>{ev.skill_name}</b> for your dog.</p>}
      {ev.description && <p className="mt-2 text-sm text-sage">{ev.description}</p>}
      {ev.kind === "walk" && !memberActive && <p className="mt-2 text-xs text-sage">Free for members. {gbp(ev.price_gbp)} per dog otherwise.</p>}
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
  const { data: cfg } = useConfig();
  const { data: me } = useMe();
  const { dogs } = useActiveDog();
  const [kind, setKind] = useState<string>(ALL);
  const [view, setView] = useState<"list" | "calendar">("list");
  const { data: events, isError, isLoading } = useQuery({ queryKey: ["events"], queryFn: () => apiGet<WhcEvent[]>("/events") });
  const { data: bookings } = useQuery({ queryKey: ["bookings"], queryFn: () => apiGet<BookingRow[]>("/bookings") });
  const memberActive = me?.membership_status === "active";
  const now = new Date();
  const upcoming = (bookings ?? []).filter((b) => b.status === "confirmed" && new Date(b.start_at) > now);
  const past = (bookings ?? []).filter((b) => !(b.status === "confirmed" && new Date(b.start_at) > now)).reverse();
  const shown = (events ?? []).filter((e) => kind === ALL || e.kind === kind);
  return (
    <div>
      <PageHeader
        title="Assessments & Monthly Walks"
        intro={
          <p data-testid="booking-pricing-line">
            <b className="text-forest">Pricing:</b> Monthly hill walk {gbp(cfg?.walk_price_gbp)} per dog — free for members — and it unlocks that walk's
            skill. Assessment day {gbp(cfg?.assessment_price_gbp)}. Cancel 48 hours or more before the start for a full refund.
          </p>
        }
      />
      <Panel title="Your Upcoming Bookings" testId="booking-upcoming">
        {upcoming.length === 0 ? <EmptyState>You are not booked into any upcoming events yet.</EmptyState> : <ul className="grid gap-2">{upcoming.map((b) => <BookingItem key={b.id} b={b} />)}</ul>}
      </Panel>
      <Panel className="mt-5" testId="booking-available">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-forest">Available to Book</h2>
          <div className="ml-auto flex rounded-lg bg-cream p-1" role="group" aria-label="View">
            {(["list", "calendar"] as const).map((v) => (
              <button key={v} type="button" onClick={() => setView(v)} aria-pressed={view === v}
                className={`rounded-md px-3 py-1 text-xs font-semibold capitalize transition-colors ${view === v ? "bg-white text-forest shadow-sm" : "text-sage hover:text-forest"}`}
                data-testid={`booking-view-${v}`}>{v}</button>
            ))}
          </div>
          <Select value={kind} onValueChange={(v: string) => setKind(v)}>
            <SelectTrigger size="sm" className="w-44" data-testid="booking-filter-select">
              <SelectValue>{(v) => (v === ALL ? "All events" : KIND[v as EventKind])}</SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>All events</SelectItem>
              <SelectItem value="walk">Hill walks</SelectItem>
              <SelectItem value="assessment">Assessment days</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {dogs.length === 0 && <EmptyState>Add a dog to book walks and assessments.</EmptyState>}
        {isLoading && <div className="h-40 animate-pulse rounded-xl bg-cream" />}
        {isError && <EmptyState>Events couldn't load. Please try again shortly.</EmptyState>}
        {events && shown.length === 0 && <EmptyState testId="booking-none">No upcoming events available for booking yet.</EmptyState>}
        {dogs.length > 0 && events && view === "calendar" && (
          <EventCalendar events={shown} bookedIds={new Set(upcoming.map((b) => b.event_id))}
            renderDay={(evs) => <div className="grid gap-4 sm:grid-cols-2">{evs.map((e) => <EventCard key={e.id} ev={e} memberActive={memberActive} />)}</div>} />
        )}
        {dogs.length > 0 && view === "list" && <div className="grid gap-4 sm:grid-cols-2">{shown.map((e) => <EventCard key={e.id} ev={e} memberActive={memberActive} />)}</div>}
      </Panel>
      <Panel className="mt-5" title="Past & Completed" testId="booking-past">
        {past.length === 0 ? <EmptyState>Your past walks and assessments will appear here.</EmptyState> : <ul className="grid gap-2">{past.map((b) => <BookingItem key={b.id} b={b} />)}</ul>}
      </Panel>
    </div>
  );
}
