import { useEffect, useState } from "react";
import { useActiveDog, useMe } from "@/lib/hooks";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiGet, apiPut, errorMessage } from "@/lib/api";
import type { Pack, PackProfile, Temperament } from "@/lib/types";
import { cn } from "@/lib/utils";
import { AVAIL, INTERESTS, TEMPER } from "./community/shared";
import { PackChat, PackMembers, WalkPlanner } from "./community/PackActivities";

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
  const canJoinNew = me?.membership_status === "active";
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
  const canJoinNew = me?.membership_status === "active";
  const { data: packs, isError } = useQuery({ queryKey: ["my-packs"], queryFn: () => apiGet<Pack[]>("/pack/mine"), enabled: !!me });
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
