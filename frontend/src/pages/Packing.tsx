import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Backpack, Check, ChevronDown, Download, Lock, Printer, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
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
import type { Booking, Dog, PackingChecklist } from "@/lib/types";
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

function Checklist({ dogId, dogs }: { dogId: string; dogs: Dog[] }) {
  const qc = useQueryClient();
  const [openDogItem, setOpenDogItem] = useState<string | null>(null);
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
  const startFreshWalk = useMutation({
    mutationFn: () => Promise.all(dogs.map((dog) => apiPut<PackingChecklist>("/guide/checklist", { checked: [], dog_id: dog.id }))),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: KEY });
      toast.success("Packing list cleared for your fresh walk");
    },
    onError: async (e) => {
      await qc.invalidateQueries({ queryKey: KEY });
      toast.error(errorMessage(e));
    },
  });
  if (isLoading) return <div className="h-64 animate-pulse rounded-[14px] bg-cream" />;
  if (isError || !data) return <EmptyState>Your packing list couldn't load.</EmptyState>;
  const done = new Set(data.checked);
  const toggle = (id: string) => save.mutate(done.has(id) ? data.checked.filter((x) => x !== id) : [...data.checked, id]);
  const renderDogSection = (section: PackingChecklist["sections"][number]) => {
    const lists = dogs.map((dog) => ({ dog, checked: new Set(dogLists?.[dog.id]?.checked ?? (dog.id === dogId ? data.checked : [])) }));
    const items = section.groups.flatMap((group) => group.items);
    const packedItems = items.reduce((total, item) => total + lists.filter(({ checked }) => checked.has(item.id)).length, 0);
    const totalItems = items.length * dogs.length;
    return (
      <Panel key={section.key} testId={`packing-section-${section.key}`}>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-heading text-xl text-forest">{section.title}</h2>
          <span className="text-xs text-sage" data-testid="dog-kit-total-count">{dogs.length} {dogs.length === 1 ? "dog" : "dogs"} · {packedItems} of {totalItems} packed</span>
        </div>
        {dogListsError && <p className="mt-2 text-xs text-red-700">Dog checkboxes couldn’t load. Please refresh before changing them.</p>}
        <div className="mt-3 divide-y divide-tan/60">
          {section.groups.map((group) => (
            <div key={group.title} className="py-3 first:pt-0 last:pb-0">
              <h3 className="mb-2 text-xs font-semibold tracking-wide text-sage uppercase">{group.title}</h3>
              <div className="divide-y divide-tan/40">
                {group.items.map((item) => {
                  const packed = lists.filter(({ checked }) => checked.has(item.id)).length;
                  const isOpen = openDogItem === item.id;
                  const allPacked = packed === dogs.length;
                  const singleDog = dogs.length === 1 ? dogs[0] : null;
                  const singleDogPacked = singleDog ? lists[0]?.checked.has(item.id) ?? false : false;
                  const toggleSingleDogItem = () => {
                    if (!singleDog) return;
                    const checked = lists[0]?.checked ?? new Set<string>();
                    const next = checked.has(item.id)
                      ? [...checked].filter((id) => id !== item.id)
                      : [...checked, item.id];
                    saveDogItem.mutate({ id: singleDog.id, checked: next });
                  };
                  return (
                    <div key={item.id} data-testid={`packing-row-${item.id}`}>
                      {singleDog ? (
                        <div className="grid w-full grid-cols-[1.5rem_minmax(0,1fr)_auto] items-center gap-2 py-3 sm:gap-3">
                          <button
                            type="button"
                            aria-pressed={singleDogPacked}
                            aria-label={`${singleDogPacked ? "Unmark" : "Mark"} ${item.label} ${singleDogPacked ? "as not packed" : "as packed"} for ${singleDog.name}`}
                            disabled={saveDogItem.isPending || startFreshWalk.isPending}
                            onClick={toggleSingleDogItem}
                            className={cn("flex size-6 items-center justify-center rounded-full border-2 transition-colors focus-visible:ring-2 focus-visible:ring-forest focus-visible:ring-offset-2", singleDogPacked ? "border-forest bg-forest text-cream" : "border-tan bg-white hover:border-forest")}
                            data-testid={`dog-kit-toggle-${item.id}-${singleDog.id}`}
                          >
                            {singleDogPacked && <Check className="size-3.5" aria-hidden />}
                          </button>
                          <span className={cn("min-w-0 text-sm", singleDogPacked ? "text-sage line-through" : "text-forest")}>{item.label}</span>
                          <span className="text-sm text-sage">{packed}/{dogs.length}</span>
                          <span className="col-start-2 col-end-4 mt-0.5 h-1.5 overflow-hidden rounded-full bg-cream">
                            <span className="block h-full rounded-full bg-forest transition-[width]" style={{ width: `${(packed / dogs.length) * 100}%` }} />
                          </span>
                        </div>
                      ) : (
                        <button
                          type="button"
                          aria-expanded={isOpen}
                          aria-controls={`dog-kit-item-${item.id}`}
                          onClick={() => setOpenDogItem(isOpen ? null : item.id)}
                          className="grid w-full grid-cols-[1.5rem_minmax(0,1fr)_auto_1.25rem] items-center gap-2 py-3 text-left sm:gap-3"
                          data-testid={`dog-kit-expand-${item.id}`}
                        >
                          <span className={cn("size-3.5 rounded-full", allPacked ? "bg-forest" : "bg-tan")} aria-hidden />
                          <span className="min-w-0 text-sm text-forest">{item.label}</span>
                          <span className="text-sm text-sage">{packed}/{dogs.length}</span>
                          <ChevronDown className={cn("size-4 text-forest transition-transform", isOpen && "rotate-180")} aria-hidden />
                          <span className="col-start-2 col-end-4 mt-0.5 h-1.5 overflow-hidden rounded-full bg-cream">
                            <span className="block h-full rounded-full bg-forest transition-[width]" style={{ width: `${(packed / dogs.length) * 100}%` }} />
                          </span>
                        </button>
                      )}
                      {!singleDog && isOpen && (
                        <div id={`dog-kit-item-${item.id}`} className="mb-3 rounded-xl bg-cream/60 p-3 sm:p-4">
                          <div className="grid gap-1 sm:grid-cols-2">
                            {lists.map(({ dog, checked }) => (
                              <label key={dog.id} className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-2 hover:bg-white/70">
                                <Checkbox
                                  checked={checked.has(item.id)}
                                  disabled={saveDogItem.isPending || startFreshWalk.isPending || (dogs.length > 1 && !dogLists)}
                                  onCheckedChange={() => {
                                    const next = checked.has(item.id)
                                      ? [...checked].filter((id) => id !== item.id)
                                      : [...checked, item.id];
                                    saveDogItem.mutate({ id: dog.id, checked: next });
                                  }}
                                  data-testid={`packing-item-${item.id}-${dog.id}`}
                                  aria-label={`${item.label} for ${dog.name}`}
                                />
                                <span className={cn("text-sm", checked.has(item.id) ? "text-sage line-through" : "text-forest")}>
                                  {dogs.length > 1 ? dog.name : checked.has(item.id) ? "Packed" : "Not packed"}
                                </span>
                              </label>
                            ))}
                          </div>
                          <Button
                            variant="outline"
                            size="sm"
                            className="mt-3 w-full rounded-full"
                            disabled={allPacked || saveDogItem.isPending || startFreshWalk.isPending || (dogs.length > 1 && !dogLists)}
                            onClick={() => lists.filter(({ checked }) => !checked.has(item.id)).forEach(({ dog, checked }) =>
                              saveDogItem.mutate({ id: dog.id, checked: [...checked, item.id] }))}
                            data-testid={`dog-kit-mark-all-${item.id}`}
                          >
                            {allPacked ? (dogs.length > 1 ? "All dogs packed" : "Packed") : (dogs.length > 1 ? "Mark all dogs as packed" : "Mark as packed")}
                          </Button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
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
                    <label className="flex cursor-pointer items-start gap-2.5 rounded-lg px-1.5 py-1 text-sm transition-colors hover:bg-cream/60" data-testid={`packing-row-${i.id}`}>
                      <Checkbox className="mt-0.5" checked={done.has(i.id)} disabled={save.isPending || startFreshWalk.isPending} onCheckedChange={() => toggle(i.id)} data-testid={`packing-item-${i.id}`} />
                      <span className={cn("transition-colors", done.has(i.id) ? "text-sage" : "text-forest")}>{i.label}</span>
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
  const hasChecks = data.checked.length > 0 || dogs.some((dog) =>
    (dogLists?.[dog.id]?.checked ?? []).some((id) => id.startsWith("dog.")),
  );
  return (
    <div className="grid gap-5">
      <PrintSheet data={data} />
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm text-sage">Ticks are saved to your account, so they follow you from laptop to phone.</p>
        <Button variant="outline" size="sm" className="ml-auto" onClick={() => printSheet("print-sheet")} data-testid="packing-print-button">
          <Printer className="size-4" /> Print one-page sheet
        </Button>
        <Button variant="outline" size="sm" disabled={!hasChecks || save.isPending || saveDogItem.isPending || startFreshWalk.isPending}
          onClick={() => window.confirm("Start a fresh walk? This clears each dog’s kit, plus the shared Human Kit and Pre-walk checks.") && startFreshWalk.mutate()} data-testid="packing-reset-button">
          <RotateCcw className="size-4" /> {startFreshWalk.isPending ? "Preparing…" : "Start a fresh walk"}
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
      <Panel className="mb-5 bg-cream/50" title="Know the outdoor access guidance" testId="packing-access-guidance">
        <p className="mb-3 text-sm text-sage">Follow the code for the country you’re walking in. Scotland has its own access code.</p>
        <div className="flex flex-wrap gap-2">
          <a href="https://www.outdooraccess-scotland.scot/" target="_blank" rel="noreferrer" className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-tan bg-white px-3 py-2 text-sm font-semibold text-forest underline-offset-2 hover:bg-cream hover:underline" data-testid="packing-scottish-access-code-link">
            Scottish Outdoor Access Code <ArrowUpRight className="size-4" aria-hidden />
          </a>
          <a href="https://www.gov.uk/government/publications/the-countryside-code/the-countryside-code-advice-for-countryside-visitors" target="_blank" rel="noreferrer" className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-tan bg-white px-3 py-2 text-sm font-semibold text-forest underline-offset-2 hover:bg-cream hover:underline" data-testid="packing-countryside-code-link">
            Countryside Code (England &amp; Wales) <ArrowUpRight className="size-4" aria-hidden />
          </a>
        </div>
      </Panel>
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
                  Membership also unlocks every skill for all your dogs and free places on official and community walks.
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
