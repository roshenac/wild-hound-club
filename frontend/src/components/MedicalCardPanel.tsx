import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { HeartPulse, Pencil, Printer } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Panel } from "@/components/ui-kit";
import { DogAvatar } from "@/components/DogAvatar";
import { useEmergencyPlan } from "@/components/EmergencyPlanCard";
import { apiGet, apiPut, errorMessage } from "@/lib/api";
import { useActiveDog, useDogPhoto } from "@/lib/hooks";
import { printSheet } from "@/lib/print";
import type { Dog, MedicalCardIn, MedicalCardOut } from "@/lib/types";

const EMPTY: Required<MedicalCardIn> = { vet_name: "", vet_phone: "", microchip: "", owner_phone: "", insurer: "", policy_no: "", allergies: "", medication: "", conditions: "" };
const FIELDS: { k: keyof MedicalCardIn; label: string; ph?: string; type?: string }[] = [
  { k: "microchip", label: "Microchip number", ph: "15 digits" },
  { k: "owner_phone", label: "Owner phone (if found)", type: "tel" },
  { k: "vet_name", label: "Vet practice" },
  { k: "vet_phone", label: "Vet phone", type: "tel" },
  { k: "insurer", label: "Insurer" },
  { k: "policy_no", label: "Policy number" },
  { k: "allergies", label: "Allergies", ph: "None known" },
  { k: "medication", label: "Medication", ph: "e.g. Apoquel 16mg daily" },
  { k: "conditions", label: "Conditions / notes for a vet", ph: "e.g. Epilepsy, anxious when handled" },
];

const cardBox: React.CSSProperties = {
  width: "85.6mm", height: "54mm", border: "1px dashed #8C8C8C", borderRadius: "3mm", padding: "3mm", boxSizing: "border-box",
  overflow: "hidden", fontFamily: "Arial, sans-serif", color: "#1D3525", fontSize: "6.8pt", lineHeight: 1.25, background: "#FBF8EE",
};

function PrintCard({ dog, c, ice }: { dog: Dog; c: MedicalCardOut; ice: string }) {
  const photo = useDogPhoto(dog);
  const kv = (k: string, v: string) => v ? <div><b>{k}:</b> {v}</div> : null;
  return createPortal(
    <div id="print-medical-card" className="hidden" data-testid="medical-print-card">
      <p style={{ fontFamily: "Arial", fontSize: "9pt", color: "#5A675C", margin: "0 0 4mm" }}>Cut along the dashed lines, fold in the middle and keep it in your kit bag or wallet.</p>
      <div style={{ display: "flex", gap: 0 }}>
        <div style={{ ...cardBox, display: "flex", gap: "3mm", borderRight: "1px dotted #8C8C8C", borderTopRightRadius: 0, borderBottomRightRadius: 0 }}>
          <div style={{ width: "22mm", flexShrink: 0, display: "grid", gap: "2mm", alignContent: "start" }}>
            {photo ? <img src={photo} alt="" style={{ width: "22mm", height: "22mm", objectFit: "cover", borderRadius: "2mm" }} />
              : <div style={{ width: "22mm", height: "22mm", borderRadius: "2mm", background: "#EFE8D3" }} />}
            <img src="/api/brand/logo-192.png" alt="" style={{ width: "12mm", height: "12mm", borderRadius: "1.5mm" }} />
          </div>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: "6pt", letterSpacing: "0.12em", color: "#8C6A38", fontWeight: 700 }}>DOG MEDICAL CARD</div>
            <div style={{ fontSize: "13pt", fontWeight: 700, margin: "0.5mm 0 1mm" }}>{dog.name}</div>
            {kv("Breed", dog.breed)}
            {kv("Born", dog.date_of_birth ? format(new Date(dog.date_of_birth), "d MMM yyyy") : "")}
            {kv("Microchip", c.microchip)}
            <div style={{ marginTop: "2mm", padding: "1.5mm 2mm", background: "#1D3525", color: "#EFE8D3", borderRadius: "1.5mm", fontWeight: 700 }}>
              If found, please call: {c.owner_phone || "________________"}
            </div>
          </div>
        </div>
        <div style={{ ...cardBox, borderLeft: "none", borderTopLeftRadius: 0, borderBottomLeftRadius: 0 }}>
          <div style={{ fontSize: "8pt", fontWeight: 700, color: "#9C2A2A", marginBottom: "1mm" }}>In an emergency</div>
          {kv("Vet", [c.vet_name, c.vet_phone].filter(Boolean).join(" · ") || "________________")}
          {kv("Emergency contact", ice)}
          {kv("Insurance", [c.insurer, c.policy_no].filter(Boolean).join(" · "))}
          {kv("Allergies", c.allergies || "None known")}
          {kv("Medication", c.medication || "None")}
          {kv("Notes", c.conditions)}
          <div style={{ marginTop: "1.5mm", color: "#5A675C", fontSize: "5.8pt" }}>Wild Hound Club · updated {format(new Date(), "d MMM yyyy")}</div>
        </div>
      </div>
    </div>,
    document.body,
  );
}

export function MedicalCardPanel() {
  const { activeDog, dogs, setActiveDogId } = useActiveDog();
  return activeDog ? <DogCard key={activeDog.id} activeDog={activeDog} dogs={dogs} setActiveDogId={setActiveDogId} /> : null;
}

function DogCard({ activeDog, dogs, setActiveDogId }: { activeDog: Dog; dogs: Dog[]; setActiveDogId: (id: string) => void }) {
  const qc = useQueryClient();
  const [revealed, setRevealed] = useState(false);
  const [printIds, setPrintIds] = useState(false);
  useEffect(() => {
    const hide = () => { setRevealed(false); setPrintIds(false); };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("afterprint", hide);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("afterprint", hide);
    };
  }, []);
  const { data: plan } = useEmergencyPlan();
  const key = ["medical-card", activeDog?.id];
  const { data, isLoading } = useQuery({ queryKey: key, queryFn: () => apiGet<MedicalCardOut>(`/guide/medical-card/${activeDog!.id}`), enabled: !!activeDog });
  const [editing, setEditing] = useState(false);
  const [f, setF] = useState<Required<MedicalCardIn>>(EMPTY);
  useEffect(() => { if (data) setF({ ...EMPTY, ...data }); }, [data]);
  const save = useMutation({
    mutationFn: () => apiPut<MedicalCardOut>(`/guide/medical-card/${activeDog!.id}`, f),
    onSuccess: (d) => { qc.setQueryData(key, d); void qc.invalidateQueries({ queryKey: ["emergency-plan"] }); setEditing(false); toast.success(`${d.dog_name}'s medical card saved`); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (!data && (!navigator.onLine || !isLoading)) return <p className="p-3 text-sm text-sage">Medical card unavailable. Connect and reload before setting out.</p>;
  if (isLoading || !data) return <div className="h-32 animate-pulse rounded-[14px] bg-cream" />;
  const ice = [plan?.ice_name, plan?.ice_phone].filter(Boolean).join(" · ");
  return (
    <Panel testId="medical-card-panel">
      <PrintCard dog={activeDog} c={printIds ? data : { ...data, microchip: "", policy_no: "" }} ice={ice} />
      <div className="flex flex-wrap items-center gap-3">
        <DogAvatar dog={activeDog} className="size-12" />
        <div className="min-w-0 flex-1">
          <h2 className="flex items-center gap-2 font-heading text-xl text-forest"><HeartPulse className="size-5 text-brick" /> {data.dog_name}'s medical card</h2>
          <p className="text-xs text-sage">A wallet-sized card for the kit bag. Also editable in My Dogs; vet details are shared with your emergency plan.</p>
        </div>
        {dogs.length > 1 && (
          <Select value={activeDog.id} onValueChange={setActiveDogId}>
            <SelectTrigger className="w-full sm:w-48" data-testid="medical-dog-select">
              <SelectValue>{(value) => dogs.find((dog) => dog.id === value)?.name ?? "Choose a dog"}</SelectValue>
            </SelectTrigger>
            <SelectContent>
              {dogs.map((dog) => (
                <SelectItem key={dog.id} value={dog.id}>
                  <span className="flex items-center gap-2"><DogAvatar dog={dog} className="size-6" />{dog.name}</span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {!editing && (
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={() => { setRevealed(false); setPrintIds(false); setEditing(true); }} data-testid="medical-edit-button"><Pencil className="size-4" /> Edit</Button>
            <Button size="sm" onClick={() => printSheet("print-medical-card")} data-testid="medical-print-button"><Printer className="size-4" /> Print card</Button>
          </div>
        )}
      </div>
      {!editing && (
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
          <Button variant="outline" size="sm" aria-pressed={revealed} onClick={() => setRevealed(!revealed)}>
            {revealed ? "Hide private details" : "Reveal private details"}
          </Button>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={printIds} onChange={e => setPrintIds(e.target.checked)} />
            Include microchip and policy numbers when printing
          </label>
          <p className="text-xs text-sage">Printed cards include phone numbers and health notes. Keep them somewhere safe.</p>
        </div>
      )}
      {editing ? (
        <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }} data-testid="medical-form">
          {FIELDS.map((x) => (
            <div key={x.k} className={x.k === "conditions" ? "grid gap-1.5 sm:col-span-2" : "grid gap-1.5"}>
              <Label htmlFor={`mc-${x.k}`}>{x.label}</Label>
              <Input id={`mc-${x.k}`} autoComplete="off" type={x.type ?? "text"} placeholder={x.ph} maxLength={x.k === "conditions" ? 300 : 200} value={f[x.k] ?? ""}
                onChange={(e) => setF({ ...f, [x.k]: e.target.value })} data-testid={`medical-${x.k}`} />
            </div>
          ))}
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={save.isPending} data-testid="medical-save-button">{save.isPending ? "Saving…" : "Save card"}</Button>
            <Button type="button" variant="ghost" onClick={() => { setF({ ...EMPTY, ...data }); setEditing(false); }} data-testid="medical-cancel-button">Cancel</Button>
          </div>
        </form>
      ) : (
        <dl className="mt-4 grid gap-x-4 gap-y-2 text-sm sm:grid-cols-3" data-testid="medical-summary">
          {[["Microchip", data.microchip], ["If found call", data.owner_phone], ["Vet", [data.vet_name, data.vet_phone].filter(Boolean).join(" · ")],
            ["Insurance", [data.insurer, data.policy_no].filter(Boolean).join(" · ")], ["Allergies", data.allergies], ["Medication", data.medication]].map(([k, v]) => (
            <div key={k}><dt className="text-xs font-semibold text-sage uppercase">{k}</dt><dd className="text-forest">{v ? (revealed ? v : "••••••") : <span className="text-sage">—</span>}</dd></div>
          ))}
        </dl>
      )}
    </Panel>
  );
}
