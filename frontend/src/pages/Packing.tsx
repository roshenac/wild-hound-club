import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Backpack, Check, Download, Lock, Printer, RotateCcw } from "lucide-react";
import { format } from "date-fns";
import { createPortal } from "react-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiBlob, apiGet, apiPut, errorMessage } from "@/lib/api";
import { useActiveDog, useMe } from "@/lib/hooks";
import { EMERGENCY_STEPS, EmergencyPlanCard, useEmergencyPlan } from "@/components/EmergencyPlanCard";
import { startCheckout } from "@/lib/payments";
import type { PackingChecklist } from "@/lib/types";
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
  const join = useMutation({ mutationFn: () => startCheckout({ kind: "membership" }), onError: (e) => toast.error(errorMessage(e)) });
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
          <Button variant="secondary" className="shrink-0" disabled={join.isPending} onClick={() => join.mutate()} data-testid="guide-join-button">
            <Lock className="size-4" /> {join.isPending ? "Opening checkout…" : "Become a member"}
          </Button>
        )}
      </div>
    </Panel>
  );
}

function Checklist() {
  const qc = useQueryClient();
  const { data, isError, isLoading } = useQuery({ queryKey: KEY, queryFn: () => apiGet<PackingChecklist>("/guide/checklist") });
  const save = useMutation({
    mutationFn: (checked: string[]) => apiPut<PackingChecklist>("/guide/checklist", { checked }),
    onMutate: (checked) => {
      const prev = qc.getQueryData<PackingChecklist>(KEY);
      if (prev) qc.setQueryData(KEY, { ...prev, checked });
      return { prev };
    },
    onError: (e, _v, ctx) => { if (ctx?.prev) qc.setQueryData(KEY, ctx.prev); toast.error(errorMessage(e)); },
    onSuccess: (d) => qc.setQueryData(KEY, d),
  });
  if (isLoading) return <div className="h-64 animate-pulse rounded-[14px] bg-cream" />;
  if (isError || !data) return <EmptyState>Your packing list couldn't load.</EmptyState>;
  const done = new Set(data.checked);
  const toggle = (id: string) => save.mutate(done.has(id) ? data.checked.filter((x) => x !== id) : [...data.checked, id]);
  return (
    <div className="grid gap-5">
      <PrintSheet data={data} />
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm text-sage">Ticks are saved to your account, so they follow you from laptop to phone.</p>
        <Button variant="outline" size="sm" className="ml-auto" onClick={() => window.print()} data-testid="packing-print-button">
          <Printer className="size-4" /> Print one-page sheet
        </Button>
        <Button variant="outline" size="sm" disabled={!data.checked.length || save.isPending}
          onClick={() => window.confirm("Untick everything for your next walk?") && save.mutate([])} data-testid="packing-reset-button">
          <RotateCcw className="size-4" /> Start a fresh walk
        </Button>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-3">
        {data.sections.map((s) => {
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
                          <label className="flex cursor-pointer items-start gap-2.5 rounded-lg px-1.5 py-1 text-sm transition-colors hover:bg-cream/60">
                            <Checkbox className="mt-0.5" checked={done.has(i.id)} onCheckedChange={() => toggle(i.id)} data-testid={`packing-item-${i.id}`} />
                            <span className={cn("transition-colors", done.has(i.id) ? "text-sage line-through" : "text-forest")}>{i.label}</span>
                          </label>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </Panel>
          );
        })}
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
  const member = me?.membership_status === "active" || me?.membership_status === "past_due" || me?.role === "admin";
  return (
    <div>
      <PageHeader title="Packing List" intro="Everything from the Trail-Ready Dog Starter Guide, ready to tick off the night before you head out." />
      <div className="grid gap-5">
        {me && <GuideCard member={member} />}
        {me && member && <EmergencyPlanCard />}
        {me && member && <Checklist />}
        {me && !member && (
          <Panel testId="packing-locked">
            <div className="flex items-start gap-3">
              <Backpack className="mt-0.5 size-6 shrink-0 text-forest" />
              <div>
                <h2 className="font-heading text-xl text-forest">A members' perk</h2>
                <p className="text-sm text-sage">
                  Members get the full guide, a tickable dog kit, human kit and pre-walk checks list that saves across devices and prints on one page,
                  plus an emergency plan with tap-to-call vet and contact numbers.
                  Membership also unlocks every skill for all your dogs and free hill walks.
                </p>
              </div>
            </div>
          </Panel>
        )}
      </div>
    </div>
  );
}
