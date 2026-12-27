import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { CalendarClock, HeartHandshake, Users } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { EmptyState, PageHeader, Panel, ProgressBar } from "@/components/ui-kit";
import { MembershipRequired } from "@/components/MembershipRequired";
import { apiGet, apiPost, errorMessage } from "@/lib/api";
import { useActiveDog, useMe } from "@/lib/hooks";
import type { PodSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS: Record<PodSummary["status"], { label: string; cls: string }> = {
  open: { label: "Starting soon", cls: "bg-honey-soft text-honey" },
  active: { label: "In progress", cls: "bg-moss-soft text-forest" },
  completed: { label: "Completed", cls: "bg-cream text-forest" },
  cancelled: { label: "Cancelled", cls: "bg-brick-soft text-brick" },
};

export const ddmm = (d: string) => format(new Date(d), "dd/MM/yyyy");

export function PodStatusPill({ status }: { status: PodSummary["status"] }) {
  return <span className={cn("rounded-full px-2.5 py-0.5 text-[11px] font-semibold", STATUS[status].cls)}>{STATUS[status].label}</span>;
}

function SpacesDots({ used, total }: { used: number; total: number }) {
  return (
    <span className="flex gap-1" aria-label={`${used} of ${total} places taken`}>
      {Array.from({ length: total }).map((_, i) => (
        <span key={i} className={cn("size-2.5 rounded-full border border-forest/40", i < used && "bg-forest")} />
      ))}
    </span>
  );
}

function JoinDialog({ pod, onClose }: { pod: PodSummary | null; onClose: () => void }) {
  const { dogs: allDogs, activeDog } = useActiveDog();
  const dogs = allDogs.filter((d) => pod?.eligible_dog_ids.includes(d.id));  // only dogs with the pod's skill unlocked
  const [selectedDogId, setSelectedDogId] = useState("");
  const dogId = dogs.some((d) => d.id === selectedDogId)
    ? selectedDogId
    : dogs.find((d) => d.id === activeDog?.id)?.id ?? dogs[0]?.id ?? "";
  const qc = useQueryClient();
  const join = useMutation({
    mutationFn: () => apiPost<PodSummary>(`/pods/${pod!.id}/join`, { dog_id: dogId }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["pods"] });
      toast.success(`You've joined ${pod!.name}`);
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const names = Object.fromEntries(dogs.map((d) => [d.id, d.name]));
  return (
    <Dialog open={!!pod} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="pod-join-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">Join {pod?.name}</DialogTitle>
          <DialogDescription>
            {pod?.duration_weeks}-week challenge starting {pod && ddmm(pod.start_date)}. {dogs.length > 1
              ? "Pick the dog who'll be training — only dogs with this skill unlocked can join."
              : dogs[0] ? `Training with ${dogs[0].name}.` : "Only dogs with this skill unlocked can join."}
          </DialogDescription>
        </DialogHeader>
        {dogs.length === 0 ? (
          <EmptyState>
            Add a dog first on <Link className="underline" to="/dogs">My dogs</Link>.
          </EmptyState>
        ) : (
          dogs.length === 1 ? (
            <p className="rounded-xl border border-tan bg-cream/40 px-3 py-2 text-sm font-medium text-forest" data-testid="pod-join-single-dog">
              Training with {dogs[0].name}
            </p>
          ) :
          <Select value={dogId} onValueChange={(v: string) => setSelectedDogId(v)}>
            <SelectTrigger className="w-full" data-testid="pod-join-dog-select">
              <SelectValue>{(v) => names[v as string] ?? "Choose a dog"}</SelectValue>
            </SelectTrigger>
            <SelectContent>
              {dogs.map((d) => (
                <SelectItem key={d.id} value={d.id}>
                  {d.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose} data-testid="pod-join-cancel-button">
            Not now
          </Button>
          <Button disabled={!dogId || join.isPending} onClick={() => join.mutate()} data-testid="pod-join-confirm-button">
            {join.isPending ? "Joining…" : "Join pod"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function PodCard({ pod, onJoin, dogName }: { pod: PodSummary; onJoin?: () => void; dogName?: string }) {
  return (
    <article className="flex animate-rise flex-col rounded-[14px] border border-tan bg-white p-4 transition-shadow duration-200 hover:shadow-[0_4px_20px_rgba(29,53,37,0.08)]" data-testid={`pod-card-${pod.id}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold tracking-[0.1em] text-[#8C6A38] uppercase">{pod.category}</span>
        <PodStatusPill status={pod.status} />
      </div>
      <h3 className="mt-1.5 text-xl font-semibold text-forest">{pod.name}</h3>
      <p className="mt-1 line-clamp-2 text-sm text-sage">{pod.objective}</p>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-sage">
        <span className="flex items-center gap-1">
          <CalendarClock className="size-3.5" /> {ddmm(pod.start_date)} · {pod.duration_weeks} weeks
        </span>
        <span className="flex items-center gap-2">
          <SpacesDots used={pod.member_count} total={pod.capacity} /> {pod.member_count}/{pod.capacity}
        </span>
      </div>
      {pod.is_member && (
        <p className="mt-2 text-sm font-medium text-forest" data-testid={`pod-dog-${pod.id}`}>
          Training with {dogName ?? "Dog unavailable"}
        </p>
      )}
      {pod.is_member && pod.status !== "open" && (
        <div className="mt-3">
          <div className="mb-1 flex justify-between text-xs text-sage">
            <span>Group participation</span>
            <span>{pod.participation_pct}%</span>
          </div>
          <ProgressBar pct={pod.participation_pct} />
        </div>
      )}
      <div className="mt-auto pt-4">
        {pod.is_member ? (
          <Link to={`/connect/pods/${pod.id}`} className="inline-flex h-9 items-center rounded-lg bg-forest px-4 text-sm font-medium text-cream transition-colors hover:bg-forest-soft" data-testid={`pod-open-${pod.id}`}>
            {pod.my_completed ? "View (completed)" : "Open pod"}
          </Link>
        ) : (
          <Button variant="outline" onClick={onJoin} data-testid={`pod-join-${pod.id}`}>
            Join this pod
          </Button>
        )}
      </div>
    </article>
  );
}

export default function Connect() {
  const { dogs } = useActiveDog();
  const { data: me } = useMe();
  const canJoin = me?.membership_status === "active" || me?.role === "admin";
  const { data, isLoading, isError } = useQuery({ queryKey: ["pods"], queryFn: () => apiGet<PodSummary[]>("/pods"), enabled: !!me && canJoin });
  const [joining, setJoining] = useState<PodSummary | null>(null);
  const mine = (data ?? []).filter((p) => p.is_member);
  const open = (data ?? []).filter((p) => !p.is_member);
  if (me && !canJoin) return <div><PageHeader title="Training Pods" /><MembershipRequired feature="Training Pods" /></div>;
  return (
    <div>
      <PageHeader
        title="Training Pods"
        intro="Small accountability groups of 3–5 members working towards one training goal together, with weekly check-ins, shared sessions and a group chat."
      />
      <section className="mb-8">
        <h2 className="mb-3 flex items-center gap-2 text-xl font-semibold text-forest">
          <Users className="size-5" /> My pods
        </h2>
        {isError && <EmptyState>Pods couldn't load right now. Please try again shortly.</EmptyState>}
        {isLoading && <div className="h-32 animate-pulse rounded-[14px] bg-cream/60" />}
        {!isLoading && !isError && mine.length === 0 && (
          <EmptyState testId="pods-mine-empty">You're not in a pod yet. Join one below to start a challenge with others.</EmptyState>
        )}
        <div className="grid gap-4 md:grid-cols-2">{mine.map((p) => <PodCard key={p.id} pod={p} dogName={dogs.find((dog) => dog.id === p.my_dog_id)?.name} />)}</div>
      </section>
      {!canJoin && <Panel className="mb-6 border-tan bg-cream/40 text-sm text-sage">
        {mine.length > 0
          ? "You can continue with the pods you already belong to. An active membership is needed to join another pod."
          : "An active membership is needed to join a Training Pod."}
      </Panel>}
      {canJoin && <section>
        <h2 className="mb-3 flex items-center gap-2 text-xl font-semibold text-forest">
          <HeartHandshake className="size-5" /> Open to join
        </h2>
        {!isLoading && !isError && open.length === 0 && (
          <EmptyState testId="pods-open-empty">
            No pods to join yet. Pods appear here for skills your dogs have unlocked — <Link className="underline" to="/skills">unlock a skill</Link> or become a member to see them all.
          </EmptyState>
        )}
        <div className="grid gap-4 md:grid-cols-2">{open.map((p) => <PodCard key={p.id} pod={p} onJoin={() => setJoining(p)} />)}</div>
        <p className="mt-3 text-xs text-sage" data-testid="pods-min-note">
          You'll see pods for the skills your dogs have unlocked. A pod needs at least 2 members to start; if fewer join, we'll move you into the next pod for that skill and let you know.
        </p>
      </section>}
      {canJoin && <Panel className="mt-8 bg-cream/40 text-sm text-sage">
        Finished a challenge? Each dog can be in one pod at a time, so once you complete a pod you can join the next one.
      </Panel>}
      {joining && canJoin && <JoinDialog key={joining.id} pod={joining} onClose={() => setJoining(null)} />}
    </div>
  );
}

export function ComingNext({ title, intro, points }: { title: string; intro: string; points: string[] }) {
  return (
    <div>
      <PageHeader title={title} intro={intro} />
      <Panel className="border-dashed" testId="coming-next-panel">
        <div className="text-[11px] font-semibold tracking-[0.1em] text-[#8C6A38] uppercase">Coming in the next build</div>
        <ul className="mt-3 grid gap-2 text-sm text-forest/85">
          {points.map((p) => (
            <li key={p} className="flex gap-2">
              <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-forest" /> {p}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
