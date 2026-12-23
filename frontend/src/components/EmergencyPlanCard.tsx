import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ambulance, Car, Clock, LocateFixed, MapPinned, MessageCircle, MessageSquareText, Pencil, Phone, Share2, Stethoscope } from "lucide-react";
import { useActiveDog } from "@/lib/hooks";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Panel } from "@/components/ui-kit";
import { apiGet, apiPut, errorMessage } from "@/lib/api";
import type { EmergencyPlan, EmergencyPlanOut } from "@/lib/types";

export const PLAN_KEY = ["emergency-plan"];
export const useEmergencyPlan = () => useQuery({ queryKey: PLAN_KEY, queryFn: () => apiGet<EmergencyPlanOut>("/guide/emergency-plan") });

const EMPTY: EmergencyPlan = { vet_name: "", vet_phone: "", ice_name: "", ice_phone: "", route: "", parking: "", grid_ref: "", dog_notes: "", finish_time: "" };
const STEPS = ["Pause, breathe, assess: people, dog, environment.", "Warmth & shelter: coat / blanket; move off exposure.",
  "Call for help: local vet, mountain rescue (999 / 112) if needed.", "Location: share app / GPX coordinates; describe features.",
  "Record: brief notes & photos for the vet."];

const tel = (p: string) => `tel:${p.replace(/[^0-9+]/g, "")}`;

function CallButton({ who, name, phone, testId, icon: Icon }: { who: string; name: string; phone: string; testId: string; icon: typeof Phone }) {
  if (!phone)
    return (
      <div className="rounded-xl border border-dashed border-tan p-3 text-sm text-sage">
        <div className="text-xs font-semibold tracking-wide uppercase">{who}</div>Not added yet
      </div>
    );
  return (
    <a href={tel(phone)} className="flex items-center gap-3 rounded-xl border border-tan bg-white p-3 transition-[border-color,transform] hover:border-forest/40 active:scale-[.98]" data-testid={testId}>
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-forest text-cream"><Icon className="size-5" /></span>
      <span className="min-w-0">
        <span className="block text-xs font-semibold tracking-wide text-sage uppercase">{who}</span>
        <span className="block truncate font-medium text-forest">{name || phone}</span>
        <span className="block text-sm text-sage">{phone} · tap to call</span>
      </span>
    </a>
  );
}

export function walkPlanMessage(p: EmergencyPlan, dogName?: string) {
  const lines = [
    `Hi${p.ice_name ? ` ${p.ice_name.split(" ")[0]}` : ""}, I'm heading out on a walk${dogName ? ` with ${dogName}` : ""}.`,
    p.route && `Route: ${p.route}`,
    p.parking && `Parked at: ${p.parking}`,
    p.grid_ref && `Grid ref / location: ${p.grid_ref}`,
    p.finish_time && `I expect to be back by ${p.finish_time}.`,
    "If you haven't heard from me by then, try my phone, then call 999 and ask for Police, then Mountain Rescue.",
    "— sent from Wild Hound Club",
  ];
  return lines.filter(Boolean).join("\n");
}

function ShareWalkPlan({ plan }: { plan: EmergencyPlan }) {
  const { activeDog } = useActiveDog();
  const msg = walkPlanMessage(plan, activeDog?.name);
  const digits = plan.ice_phone.replace(/[^0-9+]/g, "");
  const intl = digits.startsWith("+") ? digits.slice(1) : digits.startsWith("0") ? `44${digits.slice(1)}` : digits;
  const ready = !!(plan.route || plan.parking || plan.grid_ref);
  const share = async () => {
    if (navigator.share) {
      try { await navigator.share({ title: "My walk plan", text: msg }); } catch { /* cancelled */ }
    } else {
      await navigator.clipboard.writeText(msg);
      toast.success("Walk plan copied — paste it into a message");
    }
  };
  return (
    <div className="grid gap-2 rounded-xl bg-forest p-3 text-cream" data-testid="share-walk-plan">
      <div className="flex items-center gap-2 text-sm font-semibold"><Share2 className="size-4" /> Send my walk plan{plan.ice_name ? ` to ${plan.ice_name}` : ""}</div>
      {!ready ? (
        <p className="text-xs text-cream/75">Add your route, parking or grid reference first.</p>
      ) : (
        <>
          <p className="line-clamp-2 text-xs whitespace-pre-line text-cream/75" data-testid="share-walk-plan-preview">{msg}</p>
          <div className="flex flex-wrap gap-2">
            {digits && (
              <a href={`sms:${digits}?&body=${encodeURIComponent(msg)}`} className="inline-flex items-center gap-1.5 rounded-full bg-cream px-3 py-1.5 text-sm font-semibold text-forest transition-transform active:scale-95" data-testid="share-walk-plan-sms">
                <MessageSquareText className="size-4" /> Text
              </a>
            )}
            {digits && (
              <a href={`https://wa.me/${intl}?text=${encodeURIComponent(msg)}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-full bg-cream px-3 py-1.5 text-sm font-semibold text-forest transition-transform active:scale-95" data-testid="share-walk-plan-whatsapp">
                <MessageCircle className="size-4" /> WhatsApp
              </a>
            )}
            <button type="button" onClick={share} className="inline-flex items-center gap-1.5 rounded-full border border-cream/40 px-3 py-1.5 text-sm font-semibold transition-transform active:scale-95" data-testid="share-walk-plan-other">
              <Share2 className="size-4" /> Other
            </button>
          </div>
        </>
      )}
    </div>
  );
}

export function EmergencyPlanCard() {
  const qc = useQueryClient();
  const { data, isLoading, isError } = useEmergencyPlan();
  const [revealed, setRevealed] = useState(false);
  useEffect(() => {
    const hide = () => setRevealed(false);
    document.addEventListener("visibilitychange", hide);
    return () => document.removeEventListener("visibilitychange", hide);
  }, []);
  const [editing, setEditing] = useState(false);
  const [f, setF] = useState<EmergencyPlan>(EMPTY);
  useEffect(() => { if (data) setF({ ...EMPTY, ...data }); }, [data]);
  const empty = !!data && !data.vet_phone && !data.ice_phone && !data.route;
  const save = useMutation({
    mutationFn: () => apiPut<EmergencyPlanOut>("/guide/emergency-plan", f),
    onSuccess: (d) => { qc.setQueryData(PLAN_KEY, d); void qc.invalidateQueries({ queryKey: ["medical-card"] }); setEditing(false); toast.success("Emergency plan saved"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const locate = () => {
    if (!navigator.geolocation) return toast.error("Location isn't available on this device");
    navigator.geolocation.getCurrentPosition(
      (p) => setF((cur) => ({ ...cur, grid_ref: `${p.coords.latitude.toFixed(5)}, ${p.coords.longitude.toFixed(5)}` })),
      () => toast.error("Couldn't get your location — check location permission"),
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  };
  if (isLoading) return <div className="h-40 animate-pulse rounded-[14px] bg-cream" />;
  if (isError || !data) return <p className="p-3 text-sm text-sage">Connect and reload to access your emergency plan. In an emergency dial 999.</p>;
  const set = (k: keyof EmergencyPlan) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });

  return (
    <Panel testId="emergency-plan-card" className="border-brick/30">
      <div className="flex flex-wrap items-center gap-3">
        <span className="grid size-9 place-items-center rounded-full bg-brick text-white"><Ambulance className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <h2 className="font-heading text-xl text-forest">Emergency plan</h2>
          <p className="text-xs text-sage">Connect to load your plan. Take a paper copy of essential details before going off signal.</p>
        </div>
        {!editing && (
          <Button variant="outline" size="sm" onClick={() => { setRevealed(false); setEditing(true); }} data-testid="emergency-edit-button">
            <Pencil className="size-4" /> {empty ? "Fill in" : "Edit"}
          </Button>
        )}
      </div>

      {editing ? (
        <form className="mt-4 grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }} data-testid="emergency-form">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="grid gap-1.5"><Label htmlFor="ep-vn">Local vet</Label><Input id="ep-vn" maxLength={120} placeholder="e.g. Peak Vets, Hope" value={f.vet_name} onChange={set("vet_name")} data-testid="emergency-vet-name" /></div>
            <div className="grid gap-1.5"><Label htmlFor="ep-vp">Vet phone</Label><Input id="ep-vp" type="tel" maxLength={30} value={f.vet_phone} onChange={set("vet_phone")} data-testid="emergency-vet-phone" /></div>
            <div className="grid gap-1.5"><Label htmlFor="ep-in">In-case-of-emergency contact</Label><Input id="ep-in" maxLength={120} placeholder="Name" value={f.ice_name} onChange={set("ice_name")} data-testid="emergency-ice-name" /></div>
            <div className="grid gap-1.5"><Label htmlFor="ep-ip">Their phone</Label><Input id="ep-ip" type="tel" maxLength={30} value={f.ice_phone} onChange={set("ice_phone")} data-testid="emergency-ice-phone" /></div>
          </div>
          <div className="grid gap-1.5"><Label htmlFor="ep-r">Planned route</Label><Input id="ep-r" maxLength={300} placeholder="e.g. Mam Tor ridge to Lose Hill, back via Hope" value={f.route} onChange={set("route")} data-testid="emergency-route" /></div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="grid gap-1.5"><Label htmlFor="ep-ft">Expected back by</Label><Input id="ep-ft" type="time" value={f.finish_time} onChange={set("finish_time")} data-testid="emergency-finish-time" /></div>
            <div className="grid gap-1.5"><Label htmlFor="ep-p">Parking</Label><Input id="ep-p" maxLength={200} placeholder="e.g. Mam Nick car park" value={f.parking} onChange={set("parking")} data-testid="emergency-parking" /></div>
            <div className="grid gap-1.5">
              <Label htmlFor="ep-g">OS grid ref / lat-long</Label>
              <div className="flex gap-2">
                <Input id="ep-g" maxLength={60} placeholder="SK 127 836" value={f.grid_ref} onChange={set("grid_ref")} data-testid="emergency-grid" />
                <Button type="button" variant="outline" size="icon" aria-label="Use my location" onClick={locate} data-testid="emergency-locate-button"><LocateFixed className="size-4" /></Button>
              </div>
            </div>
          </div>
          <div className="grid gap-1.5"><Label htmlFor="ep-d">Dog health notes for a vet</Label><Textarea id="ep-d" maxLength={500} placeholder="Allergies, medication, microchip number…" value={f.dog_notes} onChange={set("dog_notes")} data-testid="emergency-dog-notes" /></div>
          <div className="flex gap-2">
            <Button type="submit" disabled={save.isPending} data-testid="emergency-save-button">{save.isPending ? "Saving…" : "Save plan"}</Button>
            <Button type="button" variant="ghost" onClick={() => { setF({ ...EMPTY, ...data }); setEditing(false); }} data-testid="emergency-cancel-button">Cancel</Button>
          </div>
        </form>
      ) : (
        <div className="mt-4 grid gap-4">
          <Button variant="outline" size="sm" className="justify-self-start" aria-pressed={revealed} onClick={() => setRevealed(!revealed)}>
            {revealed ? "Hide emergency details" : "Reveal contacts and walk plan"}
          </Button>
          {revealed && <>
          <div className="grid gap-2 sm:grid-cols-2">
            <CallButton who="Local vet" name={data.vet_name} phone={data.vet_phone} icon={Stethoscope} testId="emergency-call-vet" />
            <CallButton who="Emergency contact" name={data.ice_name} phone={data.ice_phone} icon={Phone} testId="emergency-call-ice" />
          </div>
          <ShareWalkPlan plan={data} />
          {(data.route || data.parking || data.grid_ref || data.finish_time) && (
            <dl className="grid gap-2 text-sm sm:grid-cols-4" data-testid="emergency-route-details">
              {data.route && <div><dt className="flex items-center gap-1 text-xs font-semibold text-sage uppercase"><MapPinned className="size-3.5" /> Route</dt><dd className="text-forest">{data.route}</dd></div>}
              {data.parking && <div><dt className="flex items-center gap-1 text-xs font-semibold text-sage uppercase"><Car className="size-3.5" /> Parking</dt><dd className="text-forest">{data.parking}</dd></div>}
              {data.finish_time && <div><dt className="flex items-center gap-1 text-xs font-semibold text-sage uppercase"><Clock className="size-3.5" /> Back by</dt><dd className="text-forest">{data.finish_time}</dd></div>}
              {data.grid_ref && <div><dt className="text-xs font-semibold text-sage uppercase">Grid ref / lat-long</dt><dd className="font-mono text-forest">{data.grid_ref}</dd></div>}
            </dl>
          )}
          {data.dog_notes && <p className="rounded-lg bg-cream/60 p-2.5 text-sm text-forest"><b>Dog notes:</b> {data.dog_notes}</p>}
          </>}
          <ol className="grid gap-1 border-t border-tan/70 pt-3 text-sm text-sage" data-testid="emergency-steps">
            {STEPS.map((s, i) => <li key={s}><b className="text-forest">{i + 1}.</b> {s}</li>)}
          </ol>
          <p className="flex items-center gap-2 justify-self-start rounded-full border border-brick/30 bg-brick-soft px-4 py-2 text-sm font-semibold text-brick" data-testid="emergency-999-info">
            <Phone className="size-4" /> In an emergency dial 999 — ask for Police, then Mountain Rescue
          </p>
        </div>
      )}
    </Panel>
  );
}

export { STEPS as EMERGENCY_STEPS };
