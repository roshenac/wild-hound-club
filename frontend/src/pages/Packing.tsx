import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Backpack, Check, CloudSun, Download, Lock, Printer, RotateCcw, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { MedicalCardPanel } from "@/components/MedicalCardPanel";
import { DogAvatar } from "@/components/DogAvatar";
import { printSheet } from "@/lib/print";
import { CLUB_DOG } from "@/lib/photos";
import { format } from "date-fns";
import { createPortal } from "react-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiBlob, apiGet, apiPut, errorMessage } from "@/lib/api";
import { useActiveDog, useMe } from "@/lib/hooks";
import { EMERGENCY_STEPS, EmergencyPlanCard, useEmergencyPlan } from "@/components/EmergencyPlanCard";
import { startCheckout } from "@/lib/payments";
import type { Booking, Dog, PackingChecklist, Weather } from "@/lib/types";
import { cn } from "@/lib/utils";

const KEY = ["packing-checklist"];

async function downloadGuide() {
  const blob = await apiBlob("/guide/download");
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "Wild-Hound-Club-Trail-Ready-Dog-Starter-Guide.pdf";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

function GuideCard({ member }: { member: boolean }) {
  const dl = useMutation({ mutationFn: downloadGuide, onError: (e) => toast.error(errorMessage(e)) });
  const join = useMutation({ mutationFn: (admin_free: boolean) => startCheckout({ kind: "membership", admin_free }), onError: (e) => toast.error(errorMessage(e)) });
  return (
    <Panel className="relative overflow-hidden bg-forest text-cream" testId="guide-card">
      <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center">
        <img src="/api/brand/logo-192.png" alt="" className="size-16 shrink-0 rounded-xl ring-1 ring-cream/20" />
        <div className="min-w-0 sm:flex-1">
          <div className="text-xs font-semibold tracking-[0.14em] text-cream/70 uppercase">Members' guide · 10 pages</div>
          <h2 className="font-heading text-2xl">Trail-Ready Dog Starter Guide</h2>
          <p className="text-sm text-cream/80">Kit lists, safety gear, trail etiquette, quick training cues, an emergency plan and a printable checklist.</p>
        </div>
        {member ? (
          <Button variant="secondary" className="shrink-0" disabled={dl.isPending} onClick={() => dl.mutate()} data-testid="guide-download-button">
            <Download className="size-4" /> {dl.isPending ? "Preparing…" : "Download PDF"}
          </Button>
        ) : (
          <Button variant="secondary" className="shrink-0" disabled={join.isPending} onClick={() => join.mutate(false)} data-testid="guide-join-button">
            <Lock className="size-4" /> {join.isPending ? "Opening checkout…" : "Become a member"}
          </Button>
        )}
      </div>
    </Panel>
  );
}

const W = {
  water: ["dog.essentials.water-bottle-collapsible-bowl", "human.food-hydration.water-bottle"],
  checks: ["checks.weather-daylight.check-forecast-temperature-and-wind", "checks.weather-daylight.adjust-kit-for-heat-cold-or-wet-conditio"],
  wet: ["dog.optional-extras.raincoat-cooling-jacket", "dog.health-protection.towel-or-drying-coat", "human.clothing.raincoat",
    "human.clothing.waterproof-trousers", "human.clothing.waterproof-warm-layer", "human.footwear.gaiters-optional"],
  hot: ["dog.optional-extras.raincoat-cooling-jacket", "human.clothing.woolly-hat-sun-hat", "human.clothing.sunglasses", "human.extras.sun-protection-spf",
    "checks.route-parking.identify-water-points-for-you-and-your-d"],
  cold: ["human.clothing.warm-gloves-windproof-gloves", "human.clothing.woolly-hat-sun-hat", "human.clothing.waterproof-warm-layer",
    "dog.health-protection.towel-or-drying-coat", "human.navigation-safety.emergency-blanket-survival-bag"],
  wind: ["human.clothing.warm-gloves-windproof-gloves", "human.clothing.buff", "human.clothing.waterproof-warm-layer"],
  fog: ["dog.id-safety.collar-light-whistle", "human.navigation-safety.head-torch-spare-batteries", "human.navigation-safety.compass",
    "human.navigation-safety.map-gpx-fully-charged-phone"],
  ice: ["dog.health-protection.paw-care-balm-booties"],
};

function weatherKit(w: Weather): { ids: string[]; reasons: string[] } {
  const ids = new Set([...W.water, ...W.checks]);
  const reasons: string[] = [];
  const add = (k: keyof typeof W, why: string) => { W[k].forEach((i) => ids.add(i)); reasons.push(why); };
  const temp = w.temp_c ?? 12, feels = w.feels_c ?? temp, rain = w.rain_chance ?? 0, wind = w.wind_kmh ?? 0;
  if (rain >= 40 || /rain|drizzle|shower|snow/i.test(w.summary)) add("wet", `${rain}% chance of rain`);
  if (temp >= 20) add("hot", `warm (${temp}°C)`);
  if (feels <= 5) add("cold", `feels like ${feels}°C`);
  if (wind >= 35) add("wind", `windy (${wind} km/h)`);
  if (/fog/i.test(w.summary)) add("fog", "fog");
  if (feels <= 0 || /snow|freez/i.test(w.summary)) add("ice", "ice or snow");
  return { ids: [...ids], reasons };
}

function WeatherKit({ checked, onKit }: { checked: string[]; onKit: (ids: string[]) => void }) {
  const [params] = useSearchParams();
  const { data: bookings } = useQuery({ queryKey: ["bookings"], queryFn: () => apiGet<Booking[]>("/bookings") });
  const upcoming = (bookings ?? []).filter((b) => b.status === "confirmed" && new Date(b.start_at) > new Date())
    .sort((a, b) => a.start_at.localeCompare(b.start_at));
  const [picked, setPicked] = useState<string | null>(null);
  const sel = upcoming.find((b) => b.id === (picked ?? params.get("booking"))) ?? upcoming[0];
  const q = sel ? new URLSearchParams({ at: sel.start_at, place: sel.location }) : null;
  const { data: w, isLoading } = useQuery({ queryKey: ["weather", q?.toString()], queryFn: () => apiGet<Weather>(`/weather?${q}`), enabled: !!q, staleTime: 30 * 60_000, retry: false });
  const kit = w?.available ? weatherKit(w) : null;
  const kitKey = kit?.ids.join(",") ?? "";
  useEffect(() => { onKit(kitKey ? kitKey.split(",") : []); }, [kitKey, onKit]);
  if (!upcoming.length) return null;
  const fresh = kit ? kit.ids.filter((i) => !checked.includes(i)) : [];
  return (
    <Panel testId="weather-kit" className="bg-honey-soft/60">
      <div className="flex flex-wrap items-center gap-3">
        <CloudSun className="size-6 text-forest" />
        <div className="min-w-0 flex-1">
          <h2 className="font-heading text-lg text-forest">Kit for the forecast</h2>
          <p className="text-xs text-sage">Pick a booked walk and we'll highlight what the weather calls for.</p>
        </div>
        <Select value={sel?.id ?? ""} onValueChange={(v: string) => setPicked(v)}>
          <SelectTrigger className="w-full sm:w-72" data-testid="weather-kit-walk-select">
            <SelectValue>{() => (sel ? `${sel.event_title} · ${format(new Date(sel.start_at), "EEE d MMM")}` : "Choose a walk")}</SelectValue>
          </SelectTrigger>
          <SelectContent>{upcoming.map((b) => <SelectItem key={b.id} value={b.id}>{b.event_title} · {format(new Date(b.start_at), "EEE d MMM")}</SelectItem>)}</SelectContent>
        </Select>
      </div>
      <div className="mt-3 text-sm" data-testid="weather-kit-result">
        {isLoading && <div className="h-6 w-56 animate-pulse rounded bg-cream" />}
        {w && !w.available && <p className="text-sage">{w.reason}</p>}
        {w?.available && kit && (
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-forest">
              <b>{w.summary}, {w.temp_c}°C</b> at {w.place}{kit.reasons.length ? ` — ${kit.reasons.join(", ")}` : " — a fair-weather day"}.
            </p>
            <span className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-[#F6E3A8] px-3 py-1 text-xs font-semibold text-[#7A5A12]" data-testid="weather-kit-highlight-count">
              <Sparkles className="size-3.5" /> {kit.ids.length ? (fresh.length ? `${fresh.length} suggested item${fresh.length > 1 ? "s" : ""} highlighted below` : "All suggested items packed") : "Nothing extra needed"}
            </span>
          </div>
        )}
      </div>
    </Panel>
  );
}

function Checklist({ dogId, dogs }: { dogId: string; dogs: Dog[] }) {
  const qc = useQueryClient();
  const [suggested, setSuggested] = useState<string[]>([]);
  const queryKey = [...KEY, dogId];
  const dogIds = dogs.map((dog) => dog.id);
  const dogListsKey = [...KEY, "dogs", dogIds];
  const { data, isError, isLoading } = useQuery({ queryKey, queryFn: () => apiGet<PackingChecklist>(`/guide/checklist?dog_id=${encodeURIComponent(dogId)}`) });
  const { data: dogLists, isError: dogListsError } = useQuery({
    queryKey: dogListsKey,
    queryFn: async () => {
      const entries = await Promise.all(dogs.map(async (dog) => {
        const checklist = await apiGet<PackingChecklist>(`/guide/checklist?dog_id=${encodeURIComponent(dog.id)}`);
        return [dog.id, checklist] as const;
      }));
      return Object.fromEntries(entries) as Record<string, PackingChecklist>;
    },
    enabled: dogs.length > 1,
  });
  const save = useMutation({
    mutationFn: (checked: string[]) => apiPut<PackingChecklist>("/guide/checklist", { checked, dog_id: dogId }),
    onMutate: (checked) => {
      const prev = qc.getQueryData<PackingChecklist>(queryKey);
      if (prev) qc.setQueryData(queryKey, { ...prev, checked });
      return { prev };
    },
    onError: (e, _v, ctx) => { if (ctx?.prev) qc.setQueryData(queryKey, ctx.prev); toast.error(errorMessage(e)); },
    onSuccess: (d) => qc.setQueryData(queryKey, d),
  });
  const saveDogItem = useMutation({
    mutationFn: ({ id, checked }: { id: string; checked: string[] }) =>
      apiPut<PackingChecklist>("/guide/checklist", { checked, dog_id: id }),
    onMutate: ({ id, checked }) => {
      const previous = qc.getQueryData<Record<string, PackingChecklist>>(dogListsKey);
      if (previous?.[id]) qc.setQueryData(dogListsKey, { ...previous, [id]: { ...previous[id], checked } });
      return { previous };
    },
    onError: (e, _v, ctx) => {
      if (ctx?.previous) qc.setQueryData(dogListsKey, ctx.previous);
      toast.error(errorMessage(e));
    },
    onSuccess: (result, { id }) => {
      qc.setQueryData<Record<string, PackingChecklist>>(dogListsKey, (previous) => previous ? { ...previous, [id]: result } : previous);
      if (id === dogId) qc.setQueryData(queryKey, result);
    },
  });
  if (isLoading) return <div className="h-64 animate-pulse rounded-[14px] bg-cream" />;
  if (isError || !data) return <EmptyState>Your packing list couldn't load.</EmptyState>;
  const done = new Set(data.checked);
  const hot = new Set(suggested);
  const toggle = (id: string) => save.mutate(done.has(id) ? data.checked.filter((x) => x !== id) : [...data.checked, id]);
  const renderDogSection = (section: PackingChecklist["sections"][number]) => {
    const lists = dogs.map((dog) => ({ dog, checked: new Set(dogLists?.[dog.id]?.checked ?? (dog.id === dogId ? data.checked : [])) }));
    return (
      <Panel key={section.key} className="lg:col-span-2" testId={`packing-section-${section.key}`}>
        <h2 className="font-heading text-xl text-forest">{section.title}</h2>
        <p className="mt-1 text-xs text-sage">Each dog has their own checkboxes.</p>
        {dogListsError && <p className="mt-2 text-xs text-red-700">Dog checkboxes couldn’t load. Please refresh before changing them.</p>}
        <div className="mt-4 overflow-x-auto">
          <div className="min-w-max">
            <div className="grid items-end gap-x-3 border-b border-tan pb-2" style={{ gridTemplateColumns: `minmax(12rem, 1fr) repeat(${dogs.length}, minmax(4.5rem, 5.5rem))` }}>
              <span className="text-xs font-semibold uppercase tracking-wide text-sage">Dog kit item</span>
              {lists.map(({ dog }) => (
                <div key={dog.id} className="flex flex-col items-center gap-1 text-center text-xs font-semibold text-forest" data-testid={`dog-kit-column-${dog.id}`}>
                  <DogAvatar dog={dog} className="size-8" />
                  <span className="max-w-20 truncate">{dog.name}</span>
                </div>
              ))}
            </div>
            {section.groups.map((group) => (
              <div key={group.title} className="mt-3">
                <h3 className="mb-1.5 text-xs font-semibold tracking-wide text-sage uppercase">{group.title}</h3>
                {group.items.map((item) => (
                  <div key={item.id} className="grid items-center gap-x-3 border-b border-tan/50 py-2" style={{ gridTemplateColumns: `minmax(12rem, 1fr) repeat(${dogs.length}, minmax(4.5rem, 5.5rem))` }} data-testid={`packing-row-${item.id}`}>
                    <span className="text-sm text-forest">{item.label}</span>
                    {lists.map(({ dog, checked }) => (
                      <Checkbox
                        key={dog.id}
                        className="mx-auto"
                        checked={checked.has(item.id)}
                        disabled={saveDogItem.isPending || (dogs.length > 1 && !dogLists)}
                        onCheckedChange={() => {
                          const next = checked.has(item.id)
                            ? [...checked].filter((id) => id !== item.id)
                            : [...checked, item.id];
                          saveDogItem.mutate({ id: dog.id, checked: next });
                        }}
                        data-testid={`packing-item-${item.id}-${dog.id}`}
                        aria-label={`${item.label} for ${dog.name}`}
                      />
                    ))}
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      </Panel>
    );
  };
  const renderSection = (s: PackingChecklist["sections"][number]) => {
    const ids = s.groups.flatMap((g) => g.items.map((i) => i.id));
    const n = ids.filter((i) => done.has(i)).length;
    return (
      <Panel key={s.key} testId={`packing-section-${s.key}`}>
        <div className="flex items-baseline justify-between gap-2">
          <h2 className="font-heading text-xl text-forest">{s.title}</h2>
          <span className={cn("rounded-full px-2 py-0.5 text-xs font-semibold", n === ids.length ? "bg-forest text-cream" : "bg-cream text-sage")} data-testid={`packing-count-${s.key}`}>
            {n === ids.length && <Check className="mr-1 inline size-3" />}{n}/{ids.length}
          </span>
        </div>
        <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-cream">
          <div className="h-full rounded-full bg-forest transition-[width] duration-300" style={{ width: `${(n / ids.length) * 100}%` }} />
        </div>
        <div className="mt-4 grid gap-4">
          {s.groups.map((g) => (
            <div key={g.title}>
              <h3 className="mb-1.5 text-xs font-semibold tracking-wide text-sage uppercase">{g.title}</h3>
              <ul className="grid gap-1">
                {g.items.map((i) => (
                  <li key={i.id}>
                    <label className={cn("flex cursor-pointer items-start gap-2.5 rounded-lg px-1.5 py-1 text-sm transition-colors",
                      hot.has(i.id) && !done.has(i.id) ? "bg-[#FBEFC6] ring-1 ring-[#E3C56B] hover:bg-[#F8E7B0]" : "hover:bg-cream/60")}
                      data-suggested={hot.has(i.id)} data-testid={`packing-row-${i.id}`}>
                      <Checkbox className="mt-0.5" checked={done.has(i.id)} onCheckedChange={() => toggle(i.id)} data-testid={`packing-item-${i.id}`} />
                      <span className={cn("transition-colors", done.has(i.id) ? "text-sage" : "text-forest")}>{i.label}</span>
                      {hot.has(i.id) && (
                        <span className="ml-auto inline-flex shrink-0 items-center gap-1 rounded-full bg-[#F6E3A8] px-1.5 py-0.5 text-[10px] font-bold text-[#7A5A12]" data-testid={`packing-suggested-${i.id}`}>
                          <Sparkles className="size-3" /> Forecast
                        </span>
                      )}
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Panel>
    );
  };
  return (
    <div className="grid gap-5">
      <PrintSheet data={data} />
      <WeatherKit checked={data.checked} onKit={setSuggested} />
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm text-sage">Ticks are saved to your account, so they follow you from laptop to phone.</p>
        <Button variant="outline" size="sm" className="ml-auto" onClick={() => printSheet("print-sheet")} data-testid="packing-print-button">
          <Printer className="size-4" /> Print one-page sheet
        </Button>
        <Button variant="outline" size="sm" disabled={!data.checked.length || save.isPending}
          onClick={() => window.confirm("Untick everything for your next walk?") && save.mutate([])} data-testid="packing-reset-button">
          <RotateCcw className="size-4" /> Start a fresh walk
        </Button>
      </div>
      <div className="hidden items-start gap-5 lg:grid lg:grid-cols-3" data-testid="packing-sections-desktop">
        {data.sections.map((section) => section.key === "dog" ? renderDogSection(section) : renderSection(section))}
      </div>
      <div className="lg:hidden" data-testid="packing-sections-mobile">
        <Tabs defaultValue={data.sections[0]?.key ?? "dog"}>
          <TabsList className="grid h-auto w-full grid-cols-3 rounded-full border border-tan bg-white p-1" aria-label="Packing checklist sections">
            {data.sections.map((s) => <TabsTrigger key={s.key} value={s.key} className="min-w-0 whitespace-normal rounded-full px-1 py-2 text-[11px] leading-tight text-sage data-active:bg-forest data-active:text-cream" data-testid={`packing-tab-${s.key}`}>{s.title === "Dog kit" ? "Dog" : s.title === "Human kit" ? "Human" : "Pre-walk checks"}</TabsTrigger>)}
          </TabsList>
          {data.sections.map((s) => <TabsContent key={s.key} value={s.key} className="mt-3">{s.key === "dog" ? renderDogSection(s) : renderSection(s)}</TabsContent>)}
        </Tabs>
      </div>
    </div>
  );
}

function PrintSheet({ data }: { data: PackingChecklist }) {
  const { activeDog } = useActiveDog();
  const { data: plan } = useEmergencyPlan();
  const done = new Set(data.checked);
  const row = (k: string, v?: string) => (
    <div style={{ display: "flex", gap: 4, borderBottom: "1px solid #D9CEB4", padding: "3px 0" }}>
      <b style={{ minWidth: 110 }}>{k}</b><span>{v || ""}</span>
    </div>
  );
  return createPortal(
    <div id="print-sheet" className="hidden" style={{ fontFamily: "Arial, sans-serif", color: "#1D3525", fontSize: "8.5pt", lineHeight: 1.3 }} data-testid="packing-print-sheet">
      <div style={{ display: "flex", alignItems: "center", gap: 12, borderBottom: "2px solid #1D3525", paddingBottom: 6, marginBottom: 8 }}>
        <img src="/api/brand/logo-192.png" alt="" style={{ width: 52, height: 52, borderRadius: 8 }} />
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: "15pt", fontWeight: 700 }}>Trail-Ready Kit Checklist{activeDog ? ` — ${activeDog.name}` : ""}</div>
          <div style={{ color: "#5A675C" }}>Wild Hound Club · printed {format(new Date(), "d MMM yyyy")} · {data.checked.length} items ticked</div>
        </div>
      </div>
      <div style={{ columnCount: 3, columnGap: 14 }}>
        {data.sections.map((s) => (
          <div key={s.key}>
            <div style={{ fontSize: "10.5pt", fontWeight: 700, background: "#1D3525", color: "#EFE8D3", padding: "2px 6px", borderRadius: 3, margin: "0 0 4px", breakAfter: "avoid" }}>{s.title}</div>
            {s.groups.map((g) => (
              <div key={g.title} style={{ breakInside: "avoid", marginBottom: 5 }}>
                <div style={{ fontWeight: 700, textTransform: "uppercase", fontSize: "7.5pt", color: "#5A675C" }}>{g.title}</div>
                {g.items.map((i) => (
                  <div key={i.id} style={{ display: "flex", gap: 5 }}>
                    <span style={{ fontSize: "10pt", lineHeight: 1 }}>{done.has(i.id) ? "☑" : "☐"}</span><span>{i.label}</span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        ))}
      </div>
      <div style={{ marginTop: 8, border: "1.5px solid #9C2A2A", borderRadius: 6, padding: "6px 8px", breakInside: "avoid" }}>
        <div style={{ fontSize: "10.5pt", fontWeight: 700, color: "#9C2A2A", marginBottom: 3 }}>Emergency plan · 999 / 112 → Police → Mountain Rescue</div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", columnGap: 16 }}>
          {row("Local vet & phone", [plan?.vet_name, plan?.vet_phone].filter(Boolean).join(" · "))}
          {row("ICE contact", [plan?.ice_name, plan?.ice_phone].filter(Boolean).join(" · "))}
          {row("Planned route", plan?.route)}
          {row("Parking", plan?.parking)}
          {row("OS grid / lat-long", plan?.grid_ref)}
          {row("Dog notes", plan?.dog_notes)}
        </div>
        <div style={{ marginTop: 4, color: "#5A675C" }}>{EMERGENCY_STEPS.map((x, i) => `${i + 1}. ${x}`).join("  ")}</div>
      </div>
    </div>,
    document.body,
  );
}

export default function Packing() {
  const { data: me } = useMe();
  const { activeDog, dogs, setActiveDogId } = useActiveDog();
  const [params] = useSearchParams();
  const bookingId = params.get("booking");
  const appliedBookingId = useRef<string | null>(null);
  const { data: bookings } = useQuery({
    queryKey: ["bookings"],
    queryFn: () => apiGet<Booking[]>("/bookings"),
    enabled: !!bookingId,
  });
  useEffect(() => {
    if (!bookingId || appliedBookingId.current === bookingId) return;
    const booking = bookings?.find((item) => item.id === bookingId && item.status === "confirmed");
    if (!booking) return;
    appliedBookingId.current = bookingId;
    if (booking.dog_id !== activeDog?.id) setActiveDogId(booking.dog_id);
  }, [activeDog?.id, bookingId, bookings, setActiveDogId]);
  const member = me?.membership_status === "active" || me?.membership_status === "past_due" || me?.role === "admin";
  return (
    <div>
      <PageHeader title="Packing List" intro="Everything from the Trail-Ready Dog Starter Guide, ready to tick off the night before you head out." />
      <div className="grid gap-5">
        {me && <GuideCard member={member} />}
        {me && member && <EmergencyPlanCard />}
        {me && member && <MedicalCardPanel />}
        {me && member && activeDog && <Checklist key={activeDog.id} dogId={activeDog.id} dogs={dogs} />}
        {me && !member && (
          <Panel testId="packing-locked" className="overflow-hidden p-0 md:p-0">
            <img src={CLUB_DOG.log} alt="A Wild Hound Club dog resting on a log" className="h-48 w-full object-cover object-[50%_40%]" />
            <div className="p-4 md:p-5">
            <div className="flex items-start gap-3">
              <Backpack className="mt-0.5 size-6 shrink-0 text-forest" />
              <div>
                <h2 className="font-heading text-xl text-forest">A members' perk</h2>
                <p className="text-sm text-sage">
                  Members get the full guide, a tickable dog kit, human kit and pre-walk checks list that saves across devices and prints on one page,
                  plus an emergency plan with tap-to-call vet and contact numbers and a printable dog medical card.
                  Membership also unlocks every skill for all your dogs and free hill walks.
                </p>
              </div>
            </div>
            </div>
          </Panel>
        )}
      </div>
    </div>
  );
}
