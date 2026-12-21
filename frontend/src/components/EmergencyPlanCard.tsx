import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ambulance, Car, LocateFixed, MapPinned, Pencil, Phone, Stethoscope } from "lucide-react";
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

const EMPTY: EmergencyPlan = { vet_name: "", vet_phone: "", ice_name: "", ice_phone: "", route: "", parking: "", grid_ref: "", dog_notes: "" };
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

export function EmergencyPlanCard() {
  const qc = useQueryClient();
  const { data, isLoading, isError } = useEmergencyPlan();
  const [editing, setEditing] = useState(false);
  const [f, setF] = useState<EmergencyPlan>(EMPTY);
  useEffect(() => { if (data) setF({ ...EMPTY, ...data }); }, [data]);
  const empty = !!data && !data.vet_phone && !data.ice_phone && !data.route;
  const save = useMutation({
    mutationFn: () => apiPut<EmergencyPlanOut>("/guide/emergency-plan", f),
    onSuccess: (d) => { qc.setQueryData(PLAN_KEY, d); setEditing(false); toast.success("Emergency plan saved"); },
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
  if (isError || !data) return null;
  const set = (k: keyof EmergencyPlan) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });

  return (
    <Panel testId="emergency-plan-card" className="border-brick/30">
      <div className="flex flex-wrap items-center gap-3">
        <span className="grid size-9 place-items-center rounded-full bg-brick text-white"><Ambulance className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <h2 className="font-heading text-xl text-forest">Emergency plan</h2>
          <p className="text-xs text-sage">Saved to your account and kept on this phone, so it still opens with no signal once you've viewed it.</p>
        </div>
        {!editing && (
          <Button variant="outline" size="sm" onClick={() => setEditing(true)} data-testid="emergency-edit-button">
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
          <div className="grid gap-2 sm:grid-cols-2">
            <CallButton who="Local vet" name={data.vet_name} phone={data.vet_phone} icon={Stethoscope} testId="emergency-call-vet" />
            <CallButton who="Emergency contact" name={data.ice_name} phone={data.ice_phone} icon={Phone} testId="emergency-call-ice" />
          </div>
          {(data.route || data.parking || data.grid_ref) && (
            <dl className="grid gap-2 text-sm sm:grid-cols-3" data-testid="emergency-route-details">
              {data.route && <div><dt className="flex items-center gap-1 text-xs font-semibold text-sage uppercase"><MapPinned className="size-3.5" /> Route</dt><dd className="text-forest">{data.route}</dd></div>}
              {data.parking && <div><dt className="flex items-center gap-1 text-xs font-semibold text-sage uppercase"><Car className="size-3.5" /> Parking</dt><dd className="text-forest">{data.parking}</dd></div>}
              {data.grid_ref && <div><dt className="text-xs font-semibold text-sage uppercase">Grid ref / lat-long</dt><dd className="font-mono text-forest">{data.grid_ref}</dd></div>}
            </dl>
          )}
          {data.dog_notes && <p className="rounded-lg bg-cream/60 p-2.5 text-sm text-forest"><b>Dog notes:</b> {data.dog_notes}</p>}
          <ol className="grid gap-1 border-t border-tan/70 pt-3 text-sm text-sage" data-testid="emergency-steps">
            {STEPS.map((s, i) => <li key={s}><b className="text-forest">{i + 1}.</b> {s}</li>)}
          </ol>
          <a href="tel:999" className="inline-flex items-center gap-2 justify-self-start rounded-full bg-brick px-4 py-2 text-sm font-semibold text-white transition-transform active:scale-95" data-testid="emergency-call-999">
            <Phone className="size-4" /> Call 999 — ask for Police, then Mountain Rescue
          </a>
        </div>
      )}
    </Panel>
  );
}

export { STEPS as EMERGENCY_STEPS };
