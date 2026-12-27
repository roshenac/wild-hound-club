import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import { useActiveDog, useConfig, useMe } from "@/lib/hooks";
import { ReviewsButton } from "@/components/WalkReviews";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { CalendarCheck, CalendarPlus, Camera, CheckCircle2, Circle, Clock, LocateFixed, Navigation, ExternalLink, Flag, Heart, MapPin, Mountain, Route, Send, Star, X, Download } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiBlob, apiDelete, apiGet, apiPost, apiPut, apiUpload, errorMessage } from "@/lib/api";
import { AdventurePhoto } from "@/components/AdventurePhoto";
import type { Adventure, Availability, Difficulty, Interest, Pack, PackMessage, PackProfile, PackWalk, PackWalkIn, Temperament, WalkResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { WeatherChip } from "@/components/WeatherChip";
import { MembershipRequired } from "@/components/MembershipRequired";
import { directionsUrl, downloadGpx, km, type LatLng } from "@/lib/geo";

const AdventureMap = lazy(() => import("@/components/AdventureMap"));

export const AVAIL: Record<Availability, string> = { weekday_mornings: "Weekday mornings", weekday_evenings: "Weekday evenings", weekends: "Weekends" };
export const INTERESTS: Record<Interest, string> = { hill_walks: "Hill walks", woodland: "Woodland", beaches: "Beaches", mantrailing: "Mantrailing", training: "Training", social: "Social walks" };
export const TEMPER: Record<Temperament, string> = { calm: "Calm around dogs", some_reactivity: "Some reactivity", reactive: "Reactive — needs space" };
export const DIFF: Record<Difficulty, string> = { easy: "Easy", moderate: "Moderate", challenging: "Challenging" };
const ALL = "__all__";

// ---------------- Explore ----------------
const useAdventures = () => useQuery({ queryKey: ["adventures"], queryFn: () => apiGet<Adventure[]>("/adventures") });

function FavouriteButton({ a }: { a: Adventure }) {
  const qc = useQueryClient();
  const toggle = useMutation({
    mutationFn: () => (a.is_favourite ? apiDelete(`/adventures/${a.id}/favourite`) : apiPut(`/adventures/${a.id}/favourite`)),
    onMutate: () => qc.setQueryData<Adventure[]>(["adventures"], (cur) => cur?.map((x) => (x.id === a.id ? { ...x, is_favourite: !x.is_favourite } : x))),
    onError: (e) => toast.error(errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: ["adventures"] }),
  });
  return (
    <button onClick={() => toggle.mutate()} aria-pressed={a.is_favourite} aria-label={a.is_favourite ? "Remove from saved" : "Save adventure"}
      className="absolute top-3 right-3 grid size-9 place-items-center rounded-full bg-white/90 shadow-sm backdrop-blur transition-transform active:scale-90"
      data-testid={`adventure-favourite-${a.id}`}>
      <Heart className={cn("size-4 transition-colors", a.is_favourite ? "fill-brick text-brick" : "text-forest")} />
    </button>
  );
}
export function Explore() {
  const { data: cfg, isLoading: configLoading } = useConfig();
  const [diff, setDiff] = useState<string>(ALL);
  const [q, setQ] = useState("");
  const [saved, setSaved] = useState(false);
  const [top, setTop] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [me, setMe] = useState<LatLng | null>(null);
  const [locating, setLocating] = useState(false);
  const { data, isError, isLoading } = useAdventures();
  const away = (a: Adventure) => (me && a.lat != null && a.lng != null ? km(me, [a.lat, a.lng]) : null);
  const filtered = (data ?? []).filter((a) => (!saved || a.is_favourite) && (diff === ALL || a.difficulty === diff) && `${a.title} ${a.area} ${a.terrain}`.toLowerCase().includes(q.toLowerCase()));
  const byDistance = (a: Adventure, b: Adventure) => (away(a) ?? 1e9) - (away(b) ?? 1e9);
  // Top rated: highest average first, more reviews breaks ties, unrated walks last (then nearest if location is on).
  const byRating = (a: Adventure, b: Adventure) => (b.rating_avg ?? -1) - (a.rating_avg ?? -1) || b.rating_count - a.rating_count || byDistance(a, b);
  const shown = top ? [...filtered].sort(byRating) : me ? [...filtered].sort(byDistance) : filtered;
  const rated = (data ?? []).filter((a) => a.rating_count > 0).length;
  if (configLoading) return null;
  if (!cfg?.adventures_visible) return <Navigate to="/booking" replace />;
  const nearMe = () => {
    if (me) return setMe(null);
    if (!navigator.geolocation) return toast.error("Location isn't available on this device");
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (p) => { setLocating(false); setMe([p.coords.latitude, p.coords.longitude]); },
      () => { setLocating(false); toast.error("Couldn't get your location — check location permission"); },
      { timeout: 10_000, maximumAge: 300_000 },
    );
  };
  return (
    <div>
      <PageHeader title="Adventures" intro="Dog-friendly routes and places picked by the Wild Hound team: hills, woodland, beaches and more." />
      <div className="mb-4 flex flex-wrap gap-3">
        <Input className="w-full sm:w-64" placeholder="Search area or terrain" value={q} onChange={(e) => setQ(e.target.value)} data-testid="explore-search" />
        <Select value={diff} onValueChange={(v: string) => setDiff(v)}>
          <SelectTrigger className="w-44" data-testid="explore-difficulty-select">
            <SelectValue>{(v) => (v === ALL ? "Any difficulty" : DIFF[v as Difficulty])}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Any difficulty</SelectItem>
            {(Object.keys(DIFF) as Difficulty[]).map((d) => <SelectItem key={d} value={d}>{DIFF[d]}</SelectItem>)}
          </SelectContent>
        </Select>
        <Button variant={saved ? "default" : "outline"} onClick={() => setSaved(!saved)} aria-pressed={saved} data-testid="explore-saved-toggle">
          <Heart className={cn("size-4", saved && "fill-current")} /> Saved ({(data ?? []).filter((a) => a.is_favourite).length})
        </Button>
        <Button variant={top ? "default" : "outline"} onClick={() => setTop(!top)} aria-pressed={top} data-testid="explore-top-rated-toggle">
          <Star className={cn("size-4", top && "fill-current")} /> Top rated{rated ? ` (${rated})` : ""}
        </Button>
        <Button variant={me ? "default" : "outline"} onClick={nearMe} disabled={locating} aria-pressed={!!me} data-testid="explore-near-me-toggle">
          <LocateFixed className="size-4" /> {locating ? "Finding you…" : me ? (top ? "Near me" : "Nearest first") : "Near me"}
        </Button>
      </div>
      {isLoading && <div className="h-48 animate-pulse rounded-[14px] bg-cream" />}
      {isError && <EmptyState>Adventures couldn't load.</EmptyState>}
      {data && (
        <Suspense fallback={<div className="mb-5 h-72 animate-pulse rounded-[14px] bg-cream" />}>
          <AdventureMap adventures={shown} selectedId={selected} me={me} onSelect={(id) => {
            setSelected(id);
            document.querySelector(`[data-testid="adventure-${id}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" });
          }} />
        </Suspense>
      )}
      {data && shown.length === 0 && <EmptyState testId="explore-empty">{saved ? "No saved adventures yet — tap the heart on any adventure to save it for a pack walk." : "No adventures listed yet — check back soon."}</EmptyState>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" data-testid="explore-list">
        {shown.map((a, i) => (
          <article key={a.id} style={{ animationDelay: `${i * 40}ms` }}
            onClick={(e) => {
              if ((e.target as HTMLElement).closest("a,button")) return;
              setSelected(a.id);
              if (a.lat != null && a.lng != null) document.querySelector('[data-testid="explore-map"]')?.scrollIntoView({ behavior: "smooth", block: "center" });
            }}
            aria-selected={selected === a.id}
            className={cn("relative flex animate-rise cursor-pointer flex-col overflow-hidden rounded-[14px] border bg-white transition-[box-shadow,border-color] duration-200",
              selected === a.id ? "border-forest shadow-[0_0_0_3px_rgba(29,53,37,0.18)]" : "border-tan hover:border-forest/40")}
            data-testid={`adventure-${a.id}`}>
            <AdventurePhoto walk={a} />
            <FavouriteButton a={a} />
            <div className="flex flex-1 flex-col p-4">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-lg font-semibold text-forest">{a.title}</h3>
                <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold", a.difficulty === "challenging" ? "bg-brick/10 text-brick" : "bg-cream text-forest")}>{DIFF[a.difficulty]}</span>
              </div>
              <ul className="mt-2 grid gap-1 text-sm text-sage">
                {a.area && <li className="flex items-center gap-1.5"><MapPin className="size-3.5" /> {a.area}
                  {away(a) != null && <span className="ml-auto rounded-full bg-cream px-2 py-0.5 text-[11px] font-semibold text-forest" data-testid={`adventure-distance-${a.id}`}>{away(a)! < 10 ? away(a)!.toFixed(1) : Math.round(away(a)!)} km away</span>}
                </li>}
                {a.terrain && <li className="flex items-center gap-1.5"><Mountain className="size-3.5" /> {a.terrain}</li>}
                {(a.distance_km > 0 || a.duration_hours > 0) && (
                  <li className="flex items-center gap-1.5"><Route className="size-3.5" /> {a.distance_km > 0 && `${a.distance_km} km`}{a.distance_km > 0 && a.duration_hours > 0 && " · "}{a.duration_hours > 0 && <><Clock className="inline size-3.5" /> {a.duration_hours} h</>}</li>
                )}
              </ul>
              {a.dog_suitability && <p className="mt-2 text-sm text-forest"><b>Dogs:</b> {a.dog_suitability}</p>}
              {a.description && <p className="mt-2 text-sm text-sage">{a.description}</p>}
              <div className="mt-auto flex flex-wrap gap-x-4 gap-y-1.5 pt-3">
                <ReviewsButton adv={a} />
                {a.lat != null && a.lng != null && (
                  <a href={directionsUrl(a.lat, a.lng)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm font-semibold text-forest hover:underline" data-testid={`adventure-card-directions-${a.id}`}>
                    <Navigation className="size-3.5" /> Get directions
                  </a>
                )}
                {a.route?.length > 1 && (
                  <button type="button" onClick={() => downloadGpx(a.title, a.route)} className="inline-flex items-center gap-1.5 text-sm font-semibold text-forest hover:underline" data-testid={`adventure-gpx-${a.id}`}>
                    <Download className="size-3.5" /> GPX
                  </button>
                )}
                {a.map_url && (
                  <a href={a.map_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm font-semibold text-forest hover:underline" data-testid={`adventure-map-${a.id}`}>
                    Open map <ExternalLink className="size-3.5" />
                  </a>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}

// ---------------- Find Your Pack ----------------
function Chips<T extends string>({ all, value, onChange, testId }: { all: Record<T, string>; value: T[]; onChange: (v: T[]) => void; testId: string }) {
  return (
    <div className="flex flex-wrap gap-2" data-testid={testId}>
      {(Object.keys(all) as T[]).map((k) => {
        const on = value.includes(k);
        return (
          <button type="button" key={k} onClick={() => onChange(on ? value.filter((x) => x !== k) : [...value, k])}
            className={cn("rounded-full border px-3 py-1.5 text-sm transition-[background-color,color,border-color,transform] active:scale-95", on ? "border-forest bg-forest text-cream" : "border-tan bg-white text-sage hover:border-forest/40 hover:text-forest")}
            data-testid={`${testId}-${k}`} aria-pressed={on}>
            {all[k]}
          </button>
        );
      })}
    </div>
  );
}

const EMPTY: PackProfile = { opted_in: false, postcode: "", included_dog_ids: [], availability: [], interests: [], temperament: "calm", good_with_dogs: true, behaviour_notes: "", share_behaviour: false, bio: "" };

function ProfileForm() {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const { dogs } = useActiveDog();
  const canJoinNew = me?.membership_status === "active" || me?.role === "admin";
  const { data } = useQuery({ queryKey: ["pack-profile"], queryFn: () => apiGet<PackProfile>("/pack/profile") });
  const [f, setF] = useState<PackProfile | null>(null);
  useEffect(() => {
    if (data && !f) setF({ ...data, included_dog_ids: data.included_dog_ids?.length ? data.included_dog_ids : dogs.length === 1 ? [dogs[0].id] : [] });
  }, [data, dogs, f]);
  const save = useMutation({
    mutationFn: () => apiPut<PackProfile>("/pack/profile", f),
    onSuccess: (p) => { qc.setQueryData(["pack-profile"], p); setF(p); toast.success(p.opted_in ? "You're in next month's matching" : "Profile saved"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (!f) return <div className="h-48 animate-pulse rounded-[14px] bg-cream" />;
  return (
    <Panel title="Your pack profile" testId="pack-profile-panel" className="lg:sticky lg:top-20">
      <form className="grid gap-5" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <label className={cn("flex items-center gap-3 rounded-xl border p-3 text-sm font-medium transition-colors", f.opted_in ? "border-forest/30 bg-forest/5 text-forest" : "border-tan text-forest")}>
          <Checkbox checked={f.opted_in} disabled={!canJoinNew && !f.opted_in} onCheckedChange={(c) => setF({ ...f, opted_in: !!c })} data-testid="pack-optin-checkbox" />
          Include me in monthly pack matching
        </label>
        {!canJoinNew && <p className="-mt-3 text-xs text-sage">Only active members are included in monthly pack matching. Your existing packs remain available while your membership is inactive.</p>}
        {dogs.length > 1 && <fieldset className="grid gap-2 rounded-xl border border-tan p-3" data-testid="pack-included-dogs">
          <legend className="px-1 text-sm font-medium text-forest">Dogs to include</legend>
          <p className="text-xs text-sage">Choose which of your dogs should be included in pack matching and shown to your pack.</p>
          {dogs.map((dog) => (
            <label key={dog.id} className="flex items-center gap-2 text-sm text-forest">
              <Checkbox
                checked={f.included_dog_ids.includes(dog.id)}
                onCheckedChange={(checked) => setF({ ...f, included_dog_ids: checked
                  ? [...new Set([...f.included_dog_ids, dog.id])]
                  : f.included_dog_ids.filter((id) => id !== dog.id) })}
                data-testid={`pack-include-dog-${dog.id}`}
              />
              {dog.name}
            </label>
          ))}
        </fieldset>}
        {dogs.length === 1 && <p className="-mt-3 text-xs text-sage">Pack matching will include {dogs[0].name}.</p>}
        <p className="-mt-3 text-xs text-sage" data-testid="pack-unmatched-note">
          Packs are 2–5 members who live near each other. If there aren't enough members near you one month, we'll let you know and you'll be first in line the next.
        </p>
        <div className="grid gap-1.5">
          <Label htmlFor="pk-pc">Postcode</Label>
          <Input id="pk-pc" maxLength={8} className="max-w-[12rem] uppercase" value={f.postcode} onChange={(e) => setF({ ...f, postcode: e.target.value })} data-testid="pack-postcode-input" />
          <p className="text-xs text-sage">Only the area (e.g. BB7) is shown to your pack.</p>
        </div>
        <div className="grid gap-2"><Label>When can you walk?</Label><Chips all={AVAIL} value={f.availability} onChange={(v) => setF({ ...f, availability: v })} testId="pack-availability" /></div>
        <div className="grid gap-2"><Label>What do you enjoy?</Label><Chips all={INTERESTS} value={f.interests} onChange={(v) => setF({ ...f, interests: v })} testId="pack-interests" /></div>
        <div className="grid gap-4 border-t border-tan/70 pt-5">
          <div className="grid gap-1.5">
            <Label>Your dog around other dogs</Label>
            <Select value={f.temperament} onValueChange={(v: string) => setF({ ...f, temperament: v as Temperament })}>
              <SelectTrigger className="w-full" data-testid="pack-temperament-select"><SelectValue>{(v) => TEMPER[v as Temperament]}</SelectValue></SelectTrigger>
              <SelectContent>{(Object.keys(TEMPER) as Temperament[]).map((t) => <SelectItem key={t} value={t}>{TEMPER[t]}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <label className="flex items-center gap-2 text-sm text-forest">
            <Checkbox checked={f.good_with_dogs} onCheckedChange={(c) => setF({ ...f, good_with_dogs: !!c })} data-testid="pack-good-with-dogs-checkbox" /> Happy walking near other dogs
          </label>
          <div className="grid gap-1.5">
            <Label htmlFor="pk-notes">Behaviour notes</Label>
            <Textarea id="pk-notes" maxLength={500} placeholder={'e.g. "needs space on narrow paths"'} value={f.behaviour_notes} onChange={(e) => setF({ ...f, behaviour_notes: e.target.value })} data-testid="pack-notes-input" />
            <label className="flex items-start gap-2 text-xs leading-relaxed text-sage">
              <Checkbox className="mt-0.5" checked={f.share_behaviour} onCheckedChange={(c) => setF({ ...f, share_behaviour: !!c })} data-testid="pack-share-behaviour-checkbox" /> Show behaviour details to my pack. The Wild Hound team always sees them for safe matching.
            </label>
          </div>
        </div>
        <div className="grid gap-1.5 border-t border-tan/70 pt-5">
          <Label htmlFor="pk-bio">A line about you</Label>
          <Input id="pk-bio" maxLength={300} placeholder="e.g. Early riser, love a muddy hill" value={f.bio} onChange={(e) => setF({ ...f, bio: e.target.value })} data-testid="pack-bio-input" />
        </div>
        <Button type="submit" className="w-full sm:w-auto sm:justify-self-start" disabled={save.isPending} data-testid="pack-profile-save-button">{save.isPending ? "Saving…" : "Save profile"}</Button>
      </form>
    </Panel>
  );
}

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

function WalkPlanner({ pack }: { pack: Pack }) {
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

function PackChat({ pack }: { pack: Pack }) {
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

function NoPackYet() {
  const { data: prof } = useQuery({ queryKey: ["pack-profile"], queryFn: () => apiGet<PackProfile>("/pack/profile") });
  const now = new Date();
  const next = format(new Date(now.getFullYear(), now.getMonth() + 1, 1), "d MMMM");
  const steps = [
    { done: !!prof?.postcode && (prof?.availability.length ?? 0) > 0, label: "Fill in your pack profile", hint: "Postcode, when you walk and what you enjoy." },
    { done: !!prof?.opted_in, label: "Opt in to monthly matching", hint: "Tick the box at the top of your profile and save." },
    { done: false, label: `Matches drafted on ${next}`, hint: "Our team checks every pack for dog safety before anyone is told." },
  ];
  return (
    <Panel testId="pack-none" className="animate-rise">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-xl font-semibold text-forest">No pack yet</h2>
        <span className={cn("rounded-full px-2.5 py-0.5 text-xs font-semibold", prof?.opted_in ? "bg-forest text-cream" : "bg-cream text-sage")} data-testid="pack-optin-status">
          {prof?.opted_in ? "In next month's matching" : "Not opted in"}
        </span>
      </div>
      <p className="mt-1 text-sm text-sage">Here's how you'll be matched with 2–5 nearby owners.</p>
      <ol className="mt-5 grid gap-4">
        {steps.map((st, i) => (
          <li key={i} className="flex gap-3" data-testid={`pack-step-${i + 1}`}>
            {st.done ? <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-forest" /> : <Circle className="mt-0.5 size-5 shrink-0 text-tan" />}
            <div>
              <div className={cn("font-medium", st.done ? "text-forest" : "text-forest/80")}>{st.label}</div>
              <div className="text-sm text-sage">{st.hint}</div>
            </div>
          </li>
        ))}
      </ol>
    </Panel>
  );
}

export function FindYourPack() {
  const { data: me } = useMe();
  const canJoinNew = me?.membership_status === "active" || me?.role === "admin";
  const { data: packs, isError } = useQuery({ queryKey: ["my-packs"], queryFn: () => apiGet<Pack[]>("/pack/mine"), enabled: !!me && canJoinNew });
  if (me && !canJoinNew) return <div><PageHeader title="Find Your Pack" /><MembershipRequired feature="Find Your Pack" /></div>;
  return (
    <div>
      <PageHeader title="Find Your Pack" intro="Each month we match small groups of 2–5 nearby owners whose dogs are a good fit. The Wild Hound team reviews every pack before anyone is told — dog safety comes first." />
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="grid content-start gap-5">
          {isError && <EmptyState>Your packs couldn't load.</EmptyState>}
          {packs?.length === 0 && <NoPackYet />}
          {packs?.map((p) => (
            <Panel key={p.id} title={`${p.name} · ${p.month}`} testId={`pack-${p.id}`}>
              <PackMembers pack={p} />
              <WalkPlanner pack={p} />
              <PackChat pack={p} />
            </Panel>
          ))}
        </div>
        {canJoinNew ? <ProfileForm /> : <Panel title="Pack matching paused" className="lg:sticky lg:top-20">
          <p className="text-sm text-sage">An active membership is needed to be included in monthly pack matching. Your existing packs remain available.</p>
        </Panel>}
      </div>
    </div>
  );
}
