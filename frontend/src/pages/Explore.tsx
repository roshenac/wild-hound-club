import { lazy, Suspense, useState } from "react";
import { Navigate } from "react-router-dom";
import { useConfig } from "@/lib/hooks";
import { ReviewsButton } from "@/components/WalkReviews";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, Download, ExternalLink, Heart, LocateFixed, MapPin, Mountain, Navigation, Route, Star } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { EmptyState, PageHeader } from "@/components/ui-kit";
import { apiDelete, apiGet, apiPut, errorMessage } from "@/lib/api";
import { AdventurePhoto } from "@/components/AdventurePhoto";
import type { Adventure, Difficulty } from "@/lib/types";
import { cn } from "@/lib/utils";
import { directionsUrl, downloadGpx, km, type LatLng } from "@/lib/geo";
import { DIFF } from "@/pages/community/shared";

const AdventureMap = lazy(() => import("@/components/AdventureMap"));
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

