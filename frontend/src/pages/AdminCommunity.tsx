import { useState } from "react";
import { parseGpx, routeLength } from "@/lib/geo";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, UserMinus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, Panel } from "@/components/ui-kit";
import { apiDelete, apiGet, apiPost, apiPut, errorMessage } from "@/lib/api";
import { DIFF, PackMembers } from "@/pages/Community";
import type { Adventure, AdventureIn, AdminFile, Difficulty, Pack, PackMember, Place, RunOut } from "@/lib/types";

const NONE = "__none__";
const EMPTY: AdventureIn = { title: "", area: "", terrain: "", difficulty: "moderate", distance_km: 0, duration_hours: 0, dog_suitability: "", description: "", map_url: "", image_file_id: null, active: true, lat: null, lng: null, route: [] };

function AdventureDialog({ adv, onClose }: { adv: Adventure | "new"; onClose: () => void }) {
  const qc = useQueryClient();
  const editing = adv !== "new" ? adv : null;
  const [f, setF] = useState<AdventureIn>(editing ? { ...editing } : EMPTY);
  const { data: files } = useQuery({ queryKey: ["admin-files"], queryFn: () => apiGet<AdminFile[]>("/admin/files") });
  const images = (files ?? []).filter((x) => x.content_type.startsWith("image/"));
  const names = Object.fromEntries(images.map((x) => [x.id, x.name]));
  const save = useMutation({
    mutationFn: () => (editing ? apiPut(`/admin/adventures/${editing.id}`, f) : apiPost("/admin/adventures", f)),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-adventures"] });
      await qc.invalidateQueries({ queryKey: ["adventures"] });
      toast.success("Adventure saved");
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const find = useMutation({
    mutationFn: () => apiGet<Place | null>(`/admin/geocode?q=${encodeURIComponent(f.area || f.title)}`),
    onSuccess: (p) => {
      if (!p) return toast.error("Couldn't find that place — enter the pin manually");
      setF((cur) => ({ ...cur, lat: Math.round(p.lat * 1e5) / 1e5, lng: Math.round(p.lng * 1e5) / 1e5 }));
      toast.success(`Pinned to ${p.name}`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const text = (k: keyof AdventureIn, label: string, max = 120) => (
    <div className="grid gap-1.5">
      <Label htmlFor={`adv-${k}`}>{label}</Label>
      <Input id={`adv-${k}`} maxLength={max} value={String(f[k] ?? "")} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`admin-adventure-${k}-input`} />
    </div>
  );
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto" data-testid="admin-adventure-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl text-forest">{editing ? "Edit adventure" : "New adventure"}</DialogTitle></DialogHeader>
        <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          {text("title", "Title")}
          <div className="grid grid-cols-2 gap-3">{text("area", "Area")}{text("terrain", "Terrain")}</div>
          <div className="grid grid-cols-3 gap-3">
            <div className="grid gap-1.5">
              <Label>Difficulty</Label>
              <Select value={f.difficulty} onValueChange={(v: string) => setF({ ...f, difficulty: v as Difficulty })}>
                <SelectTrigger className="w-full" data-testid="admin-adventure-difficulty-select"><SelectValue>{(v) => DIFF[v as Difficulty]}</SelectValue></SelectTrigger>
                <SelectContent>{(Object.keys(DIFF) as Difficulty[]).map((d) => <SelectItem key={d} value={d}>{DIFF[d]}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <div className="grid gap-1.5"><Label htmlFor="adv-km">km</Label><Input id="adv-km" type="number" step="0.1" min={0} value={f.distance_km} onChange={(e) => setF({ ...f, distance_km: Number(e.target.value) })} data-testid="admin-adventure-km-input" /></div>
            <div className="grid gap-1.5"><Label htmlFor="adv-h">Hours</Label><Input id="adv-h" type="number" step="0.5" min={0} value={f.duration_hours} onChange={(e) => setF({ ...f, duration_hours: Number(e.target.value) })} data-testid="admin-adventure-hours-input" /></div>
          </div>
          <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2">
            <div className="grid gap-1.5"><Label htmlFor="adv-lat">Map pin latitude</Label><Input id="adv-lat" type="number" step="any" value={f.lat ?? ""} onChange={(e) => setF({ ...f, lat: e.target.value === "" ? null : Number(e.target.value) })} data-testid="admin-adventure-lat-input" /></div>
            <div className="grid gap-1.5"><Label htmlFor="adv-lng">Longitude</Label><Input id="adv-lng" type="number" step="any" value={f.lng ?? ""} onChange={(e) => setF({ ...f, lng: e.target.value === "" ? null : Number(e.target.value) })} data-testid="admin-adventure-lng-input" /></div>
            <Button type="button" variant="outline" disabled={!(f.area || f.title).trim() || find.isPending} onClick={() => find.mutate()} data-testid="admin-adventure-find-pin">{find.isPending ? "Finding…" : "Find from area"}</Button>
          </div>
          <div className="flex flex-wrap items-center gap-2 rounded-lg border border-dashed border-tan p-2 text-sm" data-testid="admin-adventure-route">
            <span className="text-forest">{f.route?.length ? `Walking route: ${f.route.length} points · ${routeLength(f.route).toFixed(1)} km` : "No walking route yet"}</span>
            <label className="ml-auto cursor-pointer rounded-md border border-tan bg-white px-2.5 py-1 font-medium text-forest hover:bg-cream/60">
              {f.route?.length ? "Replace GPX" : "Upload GPX route"}
              <input type="file" accept=".gpx,application/gpx+xml" className="sr-only" data-testid="admin-adventure-gpx-input" onChange={async (e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (!file) return;
                try {
                  const route = parseGpx(await file.text());
                  setF((cur) => ({ ...cur, route, lat: cur.lat ?? route[0][0], lng: cur.lng ?? route[0][1],
                    distance_km: cur.distance_km || Math.round(routeLength(route) * 10) / 10 }));
                  toast.success(`Route added (${route.length} points)`);
                } catch (err) { toast.error(err instanceof Error ? err.message : "Couldn't read that GPX file"); }
              }} />
            </label>
            {!!f.route?.length && <Button type="button" size="sm" variant="ghost" onClick={() => setF({ ...f, route: [] })} data-testid="admin-adventure-route-remove">Remove</Button>}
          </div>
          {text("dog_suitability", "Dog suitability (e.g. livestock on route, lead needed)", 300)}
          {text("map_url", "Map link (https://…)", 500)}
          <div className="grid gap-1.5">
            <Label>Photo</Label>
            <Select value={f.image_file_id ?? NONE} onValueChange={(v: string) => setF({ ...f, image_file_id: v === NONE ? null : v })}>
              <SelectTrigger className="w-full" data-testid="admin-adventure-image-select"><SelectValue>{(v) => (v === NONE ? "No photo" : names[v as string] ?? "Photo")}</SelectValue></SelectTrigger>
              <SelectContent><SelectItem value={NONE}>No photo</SelectItem>{images.map((x) => <SelectItem key={x.id} value={x.id}>{x.name}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="grid gap-1.5"><Label htmlFor="adv-desc">Description</Label><Textarea id="adv-desc" maxLength={3000} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} data-testid="admin-adventure-description-input" /></div>
          <label className="flex items-center gap-2 text-sm text-forest"><Checkbox checked={f.active} onCheckedChange={(c) => setF({ ...f, active: !!c })} data-testid="admin-adventure-active-checkbox" /> Show to members</label>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} data-testid="admin-adventure-cancel-button">Close</Button>
            <Button type="submit" disabled={save.isPending || !f.title.trim()} data-testid="admin-adventure-save-button">{save.isPending ? "Saving…" : "Save"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function AddMember({ pack, drafts }: { pack: Pack; drafts: Pack[] }) {
  const qc = useQueryClient();
  const { data: available } = useQuery({ queryKey: ["admin-packs-available"], queryFn: () => apiGet<PackMember[]>("/admin/packs/available") });
  const add = useMutation({
    mutationFn: (uid: string) => apiPost<Pack>(`/admin/packs/${pack.id}/add/${uid}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-packs"] });
      await qc.invalidateQueries({ queryKey: ["admin-packs-available"] });
      toast.success("Pack updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const movers = drafts.filter((d) => d.id !== pack.id).flatMap((d) => d.members.map((m) => ({ m, from: d.name })));
  const options = [...(available ?? []).map((m) => ({ m, from: "" })), ...movers];
  const label = Object.fromEntries(options.map((o) => [o.m.user_id, `${o.m.first_name} ${o.m.area}${o.from ? ` — move from ${o.from}` : " — not in a pack"}`]));
  if (pack.members.length >= 5 || options.length === 0) return null;
  return (
    <Select value={NONE} onValueChange={(v: string) => v !== NONE && add.mutate(v)}>
      <SelectTrigger size="sm" className="w-full sm:w-80" data-testid={`admin-pack-add-${pack.id}`}>
        <SelectValue>{() => (add.isPending ? "Updating…" : "Add or move a member here…")}</SelectValue>
      </SelectTrigger>
      <SelectContent>
        {options.map((o) => <SelectItem key={o.m.user_id} value={o.m.user_id}>{label[o.m.user_id]}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}

function PackReview() {
  const qc = useQueryClient();
  const { data: packs, isError } = useQuery({ queryKey: ["admin-packs"], queryFn: () => apiGet<Pack[]>("/admin/packs") });
  const refresh = async () => {
    await qc.invalidateQueries({ queryKey: ["admin-packs"] });
    await qc.invalidateQueries({ queryKey: ["admin-packs-available"] });
  };
  const run = useMutation({
    mutationFn: () => apiPost<RunOut>("/admin/packs/run"),
    onSuccess: async (r) => { await refresh(); toast.success(`${r.drafts} draft pack(s) for ${r.month}: ${r.matched} matched, ${r.unmatched} not matched`); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const act = useMutation({
    mutationFn: (v: { id: string; path: string }) => apiPost<Pack>(`/admin/packs/${v.id}/${v.path}`),
    onSuccess: async () => { await refresh(); toast.success("Pack updated"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const drafts = (packs ?? []).filter((p) => p.status === "draft");
  const decided = (packs ?? []).filter((p) => p.status !== "draft").slice(0, 20);
  return (
    <Panel testId="admin-packs-panel">
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-forest">Pack matching</h2>
        <Button size="sm" className="ml-auto" disabled={run.isPending} onClick={() => run.mutate()} data-testid="admin-packs-run-button">{run.isPending ? "Matching…" : "Run matching now"}</Button>
      </div>
      <p className="mb-3 text-xs text-sage">Drafts are created automatically on the 1st of each month (re-running replaces this month's drafts). Members are only notified when you approve a pack.</p>
      {isError && <EmptyState>Packs couldn't load.</EmptyState>}
      {packs && drafts.length === 0 && <EmptyState testId="admin-packs-empty">No draft packs to review.</EmptyState>}
      <div className="grid gap-3">
        {drafts.map((p) => (
          <div key={p.id} className="rounded-xl border border-tan p-3" data-testid={`admin-pack-${p.id}`}>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <b className="text-forest">{p.name}</b><span className="text-xs text-sage">{p.month} · draft</span>
              <Button size="sm" className="ml-auto" onClick={() => act.mutate({ id: p.id, path: "approve" })} data-testid={`admin-pack-approve-${p.id}`}>Approve &amp; notify</Button>
              <Button size="sm" variant="outline" onClick={() => act.mutate({ id: p.id, path: "reject" })} data-testid={`admin-pack-reject-${p.id}`}>Reject</Button>
            </div>
            <ul className="mb-2 list-disc pl-5 text-xs text-sage">{p.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            <PackMembers pack={p} />
            <div className="mt-2 flex flex-wrap gap-2">
              {p.members.map((m) => (
                <Button key={m.user_id} size="sm" variant="ghost" onClick={() => act.mutate({ id: p.id, path: `remove/${m.user_id}` })} data-testid={`admin-pack-remove-${p.id}-${m.user_id}`}>
                  <UserMinus className="size-3.5" /> Remove {m.first_name}
                </Button>
              ))}
            </div>
            <div className="mt-2"><AddMember pack={p} drafts={drafts} /></div>
          </div>
        ))}
      </div>
      {decided.length > 0 && (
        <ul className="mt-4 grid gap-1 text-sm text-sage" data-testid="admin-packs-history">
          {decided.map((p) => <li key={p.id}>{p.month} · {p.name} · {p.status} · {p.members.map((m) => m.first_name).join(", ")}</li>)}
        </ul>
      )}
    </Panel>
  );
}

export function AdminCommunity() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<Adventure | "new" | null>(null);
  const { data: advs } = useQuery({ queryKey: ["admin-adventures"], queryFn: () => apiGet<Adventure[]>("/admin/adventures") });
  const del = useMutation({
    mutationFn: (id: string) => apiDelete(`/admin/adventures/${id}`),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ["admin-adventures"] }); toast.success("Adventure removed"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="grid gap-4">
      <PackReview />
      <Panel testId="admin-adventures-panel">
        <div className="mb-3 flex items-center gap-3">
          <h2 className="text-lg font-semibold text-forest">Adventures</h2>
          <Button size="sm" className="ml-auto" onClick={() => setEditing("new")} data-testid="admin-adventure-add-button"><Plus className="size-4" /> Add adventure</Button>
        </div>
        {advs?.length === 0 && <EmptyState>No adventures yet.</EmptyState>}
        <ul className="grid gap-2">
          {advs?.map((a) => (
            <li key={a.id} className="flex items-center gap-3 rounded-xl border border-tan p-2.5" data-testid={`admin-adventure-${a.id}`}>
              <button className="min-w-0 flex-1 text-left" onClick={() => setEditing(a)} data-testid={`admin-adventure-edit-${a.id}`}>
                <div className="truncate font-medium text-forest">{a.title}{!a.active && <span className="ml-2 text-xs text-sage">(hidden)</span>}</div>
                <div className="text-xs text-sage">{a.area} · {DIFF[a.difficulty]}</div>
              </button>
              <Button size="icon-sm" variant="ghost" aria-label={`Remove ${a.title}`} onClick={() => del.mutate(a.id)} data-testid={`admin-adventure-delete-${a.id}`}><Trash2 className="size-4" /></Button>
            </li>
          ))}
        </ul>
      </Panel>
      {editing && <AdventureDialog key={editing === "new" ? "new" : editing.id} adv={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
