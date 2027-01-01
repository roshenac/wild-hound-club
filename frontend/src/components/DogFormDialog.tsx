import { useEffect, useMemo, useState } from "react";
import { compress } from "@/lib/image";
import { BreedInput } from "@/components/BreedInput";
import type { MedicalCardIn, MedicalCardOut } from "@/lib/types";
import { apiGet as apiGetHealth } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DogAvatar } from "@/components/DogAvatar";
import { PhotoCropDialog } from "@/components/PhotoCropDialog";
import { Info } from "lucide-react";
import { apiPost, apiPut, apiUpload, errorMessage } from "@/lib/api";
import { useActiveDog, useMe } from "@/lib/hooks";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { Dog, DogIn } from "@/lib/types";


// Downscale large photos on the device before upload (keeps uploads quick on mobile data).

function DogFieldLabel({ htmlFor, label, note }: { htmlFor: string; label: string; note: string }) {
  return (
    <div className="flex items-center gap-1.5">
      <Label htmlFor={htmlFor}>{label}</Label>
      <Popover>
        <PopoverTrigger type="button" aria-label={`More information about ${label}`} data-testid={`dog-info-${htmlFor}`}
          className="inline-flex size-6 items-center justify-center rounded-full text-sage transition-colors hover:bg-cream hover:text-forest focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest">
          <Info className="size-4" />
        </PopoverTrigger>
        <PopoverContent align="start" className="w-64 text-sm leading-relaxed text-forest">{note}</PopoverContent>
      </Popover>
    </div>
  );
}

export function DogFormDialog({ open, onOpenChange, dog }: { open: boolean; onOpenChange: (o: boolean) => void; dog?: Dog }) {
  const qc = useQueryClient();
  const { setActiveDogId } = useActiveDog();
  const { data: me } = useMe();
  const [name, setName] = useState(dog?.name ?? "");
  const [breed, setBreed] = useState(dog?.breed ?? "");
  const [dob, setDob] = useState(dog?.date_of_birth ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [cropFile, setCropFile] = useState<File | null>(null);
  const [cropOpen, setCropOpen] = useState(false);
  const [photoVersion, setPhotoVersion] = useState(0);
  const EMPTY_H: Required<MedicalCardIn> = { microchip: "", owner_phone: "", insurer: "", policy_no: "", allergies: "", medication: "", conditions: "", vet_name: "", vet_phone: "" };
  const [health, setHealth] = useState<Required<MedicalCardIn>>(EMPTY_H);
  const [showHealth, setShowHealth] = useState(false);
  useEffect(() => { setShowHealth(false); setHealthDirty(false); setHealth({ ...EMPTY_H, owner_phone: dog ? "" : me?.phone ?? "" }); }, [open, dog?.id]);
  const [healthDirty, setHealthDirty] = useState(false);
  const { data: card } = useQuery({ queryKey: ["medical-card", dog?.id], queryFn: () => apiGetHealth<MedicalCardOut>(`/guide/medical-card/${dog!.id}`), enabled: open && !!dog });
  useEffect(() => {
    if (open && card && !healthDirty) setHealth({ microchip: card.microchip, owner_phone: card.owner_phone, insurer: card.insurer, policy_no: card.policy_no,
      allergies: card.allergies, medication: card.medication, conditions: card.conditions, vet_name: card.vet_name, vet_phone: card.vet_phone });
  }, [open, card, healthDirty]);
  useEffect(() => {
    if (open && !healthDirty && !health.owner_phone && me?.phone && (!dog || card)) {
      setHealth((current) => ({ ...current, owner_phone: me.phone }));
    }
  }, [open, dog, card, health.owner_phone, healthDirty, me?.phone]);
  const setH = (k: keyof MedicalCardIn) => (e: React.ChangeEvent<HTMLInputElement>) => { setHealthDirty(true); setHealth({ ...health, [k]: e.target.value }); };
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview);
  }, [preview]);

  const save = useMutation({
    mutationFn: async () => {
      const body: DogIn = { name: name.trim(), breed: breed.trim(), date_of_birth: dob || null };
      const saved = dog ? await apiPut<Dog>(`/dogs/${dog.id}`, body) : await apiPost<Dog>("/dogs", body);
      if (healthDirty || (health.owner_phone && health.owner_phone !== (card?.owner_phone ?? ""))) {
        await apiPut<MedicalCardOut>(`/guide/medical-card/${saved.id}`, health);
      }
      if (file) {
        const form = new FormData();
        const blob = await compress(file);
        const ext = ({ "image/png": "png", "image/webp": "webp", "image/heic": "heic", "image/heif": "heic" } as Record<string, string>)[file.type] ?? "jpg";
        const fname = blob === file ? `photo.${ext}` : "photo.jpg";
        form.append("file", blob, fname);
        try {
          return await apiUpload<Dog>(`/dogs/${saved.id}/photo`, form);
        } catch (e) {
          toast.error(`${saved.name} was saved, but the photo didn't upload: ${errorMessage(e)}`);
          return saved;
        }
      }
      return saved;
    },
    onSuccess: async (saved) => {
      await qc.invalidateQueries({ queryKey: ["dogs"] });
      await qc.invalidateQueries({ queryKey: ["dog-photo", saved.id] });
      await qc.invalidateQueries({ queryKey: ["medical-card"] });
      await qc.invalidateQueries({ queryKey: ["emergency-plan"] });
      setHealthDirty(false);
      setPhotoVersion((v) => v + 1);
      if (!dog) setActiveDogId(saved.id);
      toast.success(dog ? `${saved.name}'s profile updated` : `${saved.name} has joined the pack`);
      onOpenChange(false);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const onFile = (f: File | null) => {
    if (f && f.size > 30 * 1024 * 1024) {
      toast.error("That photo is too large. Please choose one under 30 MB.");
      return;
    }
    if (f) {
      setCropFile(f);
      setCropOpen(true);
    }
  };

  return (
    <>
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-md" data-testid="dog-form-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">{dog ? `Edit ${dog.name}` : "Add a dog"}</DialogTitle>
              <DialogDescription>Each dog keeps its own skills, practice history and Adventure Passport.</DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          <div className="flex items-center gap-4">
            {preview ? (
              <img src={preview} alt="" className="size-16 rounded-full border border-tan object-cover" />
            ) : (
              <DogAvatar dog={dog} className="size-16" version={photoVersion} />
            )}
            <div className="grid gap-1.5">
              <DogFieldLabel htmlFor="dog-photo" label="Photograph" note="Used as your dog’s picture around the app and on their medical card." />
              <Input
                id="dog-photo"
                type="file"
                accept="image/*"
                data-testid="dog-form-photo-input"
                onChange={(e) => { onFile(e.target.files?.[0] ?? null); e.target.value = ""; }}
              />
            </div>
          </div>
          <div className="grid gap-1.5">
            <DogFieldLabel htmlFor="dog-name" label="Name" note="Shown across your dog’s profile, skills, logs, pack and walk details." />
            <Input id="dog-name" required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} data-testid="dog-form-name-input" />
          </div>
          <div className="grid gap-1.5">
            <DogFieldLabel htmlFor="dog-breed" label="Breed" note="Shown on your dog’s profile, medical card and where your dog appears in community areas." />
            <BreedInput id="dog-breed" value={breed} onChange={setBreed} testId="dog-form-breed-input" />
          </div>
          <div className="grid gap-1.5">
            <DogFieldLabel htmlFor="dog-dob" label="Date of birth" note="Used to show your dog’s age and birth date on their profile and medical card." />
            <Input id="dog-dob" type="date" value={dob} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDob(e.target.value)} data-testid="dog-form-dob-input" />
          </div>
          <details className="group rounded-xl border border-tan p-3" data-testid="dog-form-health-section"
            onToggle={e => { if (!e.currentTarget.open) setShowHealth(false); }}>
            <summary className="cursor-pointer list-none text-sm font-semibold text-forest">
              Health, vet &amp; insurance <span className="font-normal text-sage">(optional · used on the medical card and emergency plan)</span>
            </summary>
            {dog && !card && <p>Connect to load and edit health details.</p>}
            <fieldset disabled={!!dog && !card}>
            <Button type="button" variant="outline" size="sm" className="mt-3" aria-pressed={showHealth}
              onClick={() => setShowHealth(!showHealth)}>{showHealth ? "Hide numbers" : "Reveal numbers"}</Button>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {([["microchip", "Microchip number"], ["owner_phone", "Owner phone (if found)"], ["vet_name", "Vet practice"], ["vet_phone", "Vet phone"],
                ["insurer", "Insurer"], ["policy_no", "Policy number"], ["allergies", "Allergies"], ["medication", "Medication"]] as [keyof MedicalCardIn, string][]).map(([k, label]) => (
                <div key={k} className="grid min-w-0 gap-1.5">
                  <DogFieldLabel htmlFor={`dog-h-${k}`} label={label} note={({
                    microchip: "Printed on the dog’s medical card if you choose to include it.",
                    owner_phone: "Starts with your account phone number. You can change it for this dog only; it’s printed on the medical card if your dog is found.",
                    vet_name: "Printed on the medical card and shared with your emergency plan.",
                    vet_phone: "Printed on the medical card and shared with your emergency plan for tap-to-call.",
                    insurer: "Printed on the dog’s medical card.",
                    policy_no: "Printed on the medical card only when you choose to include private numbers.",
                    allergies: "Printed on the dog’s medical card for emergencies.",
                    medication: "Printed on the dog’s medical card for emergencies.",
                    conditions: "Printed on the dog’s medical card for a vet in an emergency.",
                  } as Record<keyof MedicalCardIn, string>)[k]} />
                  {!showHealth && (k.endsWith("phone") || k === "microchip" || k === "policy_no") ?
                    <Input id={`dog-h-${k}`} readOnly value={health[k] ? "••••••" : ""} placeholder="Reveal to edit" onClick={() => setShowHealth(true)} /> :
                  <Input id={`dog-h-${k}`} autoComplete="off" type={k.endsWith("phone") ? "tel" : "text"}
                    maxLength={200} value={health[k] ?? ""} onChange={setH(k)} data-testid={`dog-form-${k}`} />}
                </div>
              ))}
              <div className="grid gap-1.5 sm:col-span-2">
                <DogFieldLabel htmlFor="dog-h-conditions" label="Conditions / notes for a vet" note="Printed on the dog’s medical card for a vet in an emergency." />
                <Input id="dog-h-conditions" maxLength={300} value={health.conditions} onChange={setH("conditions")} data-testid="dog-form-conditions" />
              </div>
              <p className="text-xs text-sage sm:col-span-2">Vet details are shared by all your dogs and your emergency plan. These details are private to your account and appear on printed cards.</p>
            </div>
            </fieldset>
          </details>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)} data-testid="dog-form-cancel-button">
              Cancel
            </Button>
            <Button type="submit" disabled={save.isPending || !name.trim()} data-testid="dog-form-submit-button">
              {save.isPending ? "Saving…" : dog ? "Save changes" : "Add dog"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
      <PhotoCropDialog file={cropFile} open={cropOpen} title="dog photo"
        onCancel={() => { setCropOpen(false); setCropFile(null); }}
        onCrop={(cropped) => { setFile(cropped); setCropOpen(false); setCropFile(null); }} />
    </>
  );
}
