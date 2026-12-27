import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DogAvatar } from "@/components/DogAvatar";
import { DogFormDialog } from "@/components/DogFormDialog";
import { BadgeShelf } from "@/components/BadgeShelf";
import { EmptyState, PageHeader } from "@/components/ui-kit";
import { apiDelete, errorMessage } from "@/lib/api";
import { dogAge, useActiveDog } from "@/lib/hooks";
import type { Dog } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function Dogs() {
  const { dogs, activeDog, setActiveDogId, isLoading, isError } = useActiveDog();
  const [editing, setEditing] = useState<Dog | "new" | null>(null);
  const [deleting, setDeleting] = useState<Dog | null>(null);
  const qc = useQueryClient();

  const del = useMutation({
    mutationFn: (d: Dog) => apiDelete<void>(`/dogs/${d.id}`),
    onSuccess: async (_, d) => {
      await qc.invalidateQueries({ queryKey: ["dogs"] });
      toast.success(`${d.name}'s profile was removed`);
      setDeleting(null);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <PageHeader title="My Dogs" intro="Each dog has its own photo, skills, practice history and Adventure Passport." />
        <Button onClick={() => setEditing("new")} data-testid="dogs-add-button" className="mt-1 shrink-0">
          <Plus className="size-4" /> Add dog
        </Button>
      </div>
      {isError && <EmptyState>Your dogs couldn't load right now. Please refresh.</EmptyState>}
      {!isLoading && !isError && dogs.length === 0 && <EmptyState testId="dogs-empty">No dogs yet. Add your first dog to begin.</EmptyState>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" data-testid="dogs-list">
        {dogs.map((d) => {
          const active = d.id === activeDog?.id;
          return (
            <article
              key={d.id}
              data-testid={`dog-card-${d.id}`}
              className={cn("animate-rise rounded-[14px] border bg-white p-4 transition-[border-color] duration-200", active ? "border-forest" : "border-tan")}
            >
              <div className="flex items-center gap-3">
                <DogAvatar dog={d} className="size-16" />
                <div className="min-w-0">
                  <h3 className="truncate text-xl font-semibold text-forest" data-testid={`dog-card-name-${d.id}`}>
                    {d.name}
                  </h3>
                  <p className="truncate text-sm text-sage">{d.breed || "Breed not set"}</p>
                  <p className="text-xs text-sage/80">
                    {dogAge(d.date_of_birth)}
                    {d.date_of_birth && ` · born ${format(new Date(d.date_of_birth), "dd/MM/yyyy")}`}
                  </p>
                </div>
              </div>
              <BadgeShelf dog={d} />
              <div className="mt-4 flex items-center gap-2">
                {active ? (
                  <span className="rounded-full bg-moss-soft px-3 py-1 text-xs font-semibold text-forest">Active dog</span>
                ) : (
                  <Button size="sm" variant="outline" onClick={() => setActiveDogId(d.id)} data-testid={`dog-card-select-${d.id}`}>
                    Make active
                  </Button>
                )}
                <Button size="icon-sm" variant="ghost" className="ml-auto" aria-label={`Edit ${d.name}`} onClick={() => setEditing(d)} data-testid={`dog-card-edit-${d.id}`}>
                  <Pencil className="size-4" />
                </Button>
                <Button size="icon-sm" variant="ghost" aria-label={`Remove ${d.name}`} onClick={() => setDeleting(d)} data-testid={`dog-card-delete-${d.id}`}>
                  <Trash2 className="size-4 text-brick" />
                </Button>
              </div>
            </article>
          );
        })}
      </div>

      {editing && (
        <DogFormDialog
          key={editing === "new" ? "new" : editing.id}
          open
          onOpenChange={(o) => !o && setEditing(null)}
          dog={editing === "new" ? undefined : editing}
        />
      )}

      <Dialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)}>
        <DialogContent data-testid="dog-delete-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading text-forest">Remove {deleting?.name}?</DialogTitle>
            <DialogDescription>This permanently deletes {deleting?.name}'s profile, progress and points. It can't be undone.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" data-testid="dog-delete-cancel-button" />}>Keep</DialogClose>
            <Button variant="destructive" disabled={del.isPending} onClick={() => deleting && del.mutate(deleting)} data-testid="dog-delete-confirm-button">
              {del.isPending ? "Removing…" : "Remove"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
