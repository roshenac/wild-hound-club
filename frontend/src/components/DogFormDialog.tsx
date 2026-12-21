import { useEffect, useMemo, useState } from "react";
import type { MedicalCardIn, MedicalCardOut } from "@/lib/types";
import { apiGet as apiGetHealth } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DogAvatar } from "@/components/DogAvatar";
import { apiPost, apiPut, apiUpload, errorMessage } from "@/lib/api";
import { useActiveDog } from "@/lib/hooks";
import type { Dog, DogIn } from "@/lib/types";

const MAX_BYTES = 8 * 1024 * 1024;

// Downscale large photos on the device before upload (keeps uploads quick on mobile data).
async function compress(file: File): Promise<Blob> {
  if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size < 600_000) return file;
  const bmp = await createImageBitmap(file);
  const scale = Math.min(1, 1400 / Math.max(bmp.width, bmp.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bmp.width * scale);
  canvas.height = Math.round(bmp.height * scale);
  canvas.getContext("2d")!.drawImage(bmp, 0, 0, canvas.width, canvas.height);
  return await new Promise<Blob>((res) => canvas.toBlob((b) => res(b ?? file), "image/jpeg", 0.85));
}

export function DogFormDialog({ open, onOpenChange, dog }: { open: boolean; onOpenChange: (o: boolean) => void; dog?: Dog }) {
  const qc = useQueryClient();
  const { setActiveDogId } = useActiveDog();
  const [name, setName] = useState(dog?.name ?? "");
  const [breed, setBreed] = useState(dog?.breed ?? "");
  const [dob, setDob] = useState(dog?.date_of_birth ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [photoVersion, setPhotoVersion] = useState(0);
  const EMPTY_H: Required<MedicalCardIn> = { microchip: "", owner_phone: "", insurer: "", policy_no: "", allergies: "", medication: "", conditions: "", vet_name: "", vet_phone: "" };
  const [health, setHealth] = useState<Required<MedicalCardIn>>(EMPTY_H);
  const [healthDirty, setHealthDirty] = useState(false);
  const { data: card } = useQuery({ queryKey: ["medical-card", dog?.id], queryFn: () => apiGetHealth<MedicalCardOut>(`/guide/medical-card/${dog!.id}`), enabled: open && !!dog });
  useEffect(() => {
    if (card && !healthDirty) setHealth({ microchip: card.microchip, owner_phone: card.owner_phone, insurer: card.insurer, policy_no: card.policy_no,
      allergies: card.allergies, medication: card.medication, conditions: card.conditions, vet_name: card.vet_name, vet_phone: card.vet_phone });
  }, [card, healthDirty]);
  const setH = (k: keyof MedicalCardIn) => (e: React.ChangeEvent<HTMLInputElement>) => { setHealthDirty(true); setHealth({ ...health, [k]: e.target.value }); };
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview);
  }, [preview]);

  const save = useMutation({
    mutationFn: async () => {
      const body: DogIn = { name: name.trim(), breed: breed.trim(), date_of_birth: dob || null };
      const saved = dog ? await apiPut<Dog>(`/dogs/${dog.id}`, body) : await apiPost<Dog>("/dogs", body);
      if (healthDirty) await apiPut<MedicalCardOut>(`/guide/medical-card/${saved.id}`, health);
      if (file) {
        const form = new FormData();
        const blob = await compress(file);
        const fname = blob === file ? file.name : file.name.replace(/\.[^.]+$/, "") + ".jpg";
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
    if (f && f.size > MAX_BYTES * 2) {
      toast.error("That photo is too large. Please choose one under 16 MB.");
      return;
    }
    setFile(f);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-md" data-testid="dog-form-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">{dog ? `Edit ${dog.name}` : "Add a dog"}</DialogTitle>
          <DialogDescription>Each dog keeps its own skills, practice history and points.</DialogDescription>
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
              <Label htmlFor="dog-photo">Photograph</Label>
              <Input
                id="dog-photo"
                type="file"
                accept="image/jpeg,image/png,image/webp,image/heic"
                data-testid="dog-form-photo-input"
                onChange={(e) => onFile(e.target.files?.[0] ?? null)}
              />
            </div>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="dog-name">Name</Label>
            <Input id="dog-name" required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} data-testid="dog-form-name-input" />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="dog-breed">Breed</Label>
            <Input id="dog-breed" maxLength={80} value={breed} onChange={(e) => setBreed(e.target.value)} placeholder="e.g. Border Collie" data-testid="dog-form-breed-input" />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="dog-dob">Date of birth</Label>
            <Input id="dog-dob" type="date" value={dob} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDob(e.target.value)} data-testid="dog-form-dob-input" />
          </div>
          <details className="group rounded-xl border border-tan p-3" data-testid="dog-form-health-section">
            <summary className="cursor-pointer list-none text-sm font-semibold text-forest">
              Health, vet &amp; insurance <span className="font-normal text-sage">(optional · used on the medical card and emergency plan)</span>
            </summary>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {([["microchip", "Microchip number"], ["owner_phone", "Owner phone (if found)"], ["vet_name", "Vet practice"], ["vet_phone", "Vet phone"],
                ["insurer", "Insurer"], ["policy_no", "Policy number"], ["allergies", "Allergies"], ["medication", "Medication"]] as [keyof MedicalCardIn, string][]).map(([k, label]) => (
                <div key={k} className="grid min-w-0 gap-1.5">
                  <Label htmlFor={`dog-h-${k}`}>{label}</Label>
                  <Input id={`dog-h-${k}`} type={k.endsWith("phone") ? "tel" : "text"} maxLength={200} value={health[k] ?? ""} onChange={setH(k)} data-testid={`dog-form-${k}`} />
                </div>
              ))}
              <div className="grid gap-1.5 sm:col-span-2">
                <Label htmlFor="dog-h-conditions">Conditions / notes for a vet</Label>
                <Input id="dog-h-conditions" maxLength={300} value={health.conditions} onChange={setH("conditions")} data-testid="dog-form-conditions" />
              </div>
              <p className="text-xs text-sage sm:col-span-2">Vet details are shared by all your dogs and your emergency plan.</p>
            </div>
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
  );
}
