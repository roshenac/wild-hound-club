import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { Lightbulb, MessageSquareText, Star } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { apiDelete, apiGet, apiPut, errorMessage } from "@/lib/api";
import { useActiveDog } from "@/lib/hooks";
import type { Adventure, Review, ReviewIn } from "@/lib/types";
import { cn } from "@/lib/utils";

const NONE = "__none__";
const WORDS = ["", "Not for us", "OK", "Good", "Great", "Brilliant"];

export function Stars({ value, size = "size-3.5", className }: { value: number; size?: string; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-0.5", className)} aria-label={`${value} out of 5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Star key={n} className={cn(size, n <= Math.round(value) ? "fill-[#C8962E] text-[#C8962E]" : "text-tan")} />
      ))}
    </span>
  );
}

function StarPicker({ value, onChange }: { value: number; onChange: (n: number) => void }) {
  return (
    <div className="flex items-center gap-1" role="radiogroup" aria-label="Your rating" data-testid="review-star-picker">
      {[1, 2, 3, 4, 5].map((n) => (
        <button key={n} type="button" role="radio" aria-checked={value === n} aria-label={`${n} star${n > 1 ? "s" : ""}`}
          onClick={() => onChange(n)} className="rounded p-0.5 transition-transform duration-150 hover:scale-110 active:scale-95"
          data-testid={`review-star-${n}`}>
          <Star className={cn("size-7", n <= value ? "fill-[#C8962E] text-[#C8962E]" : "text-tan")} />
        </button>
      ))}
      <span className="ml-2 text-sm text-sage">{WORDS[value]}</span>
    </div>
  );
}

function ReviewForm({ adv, mine, onDone }: { adv: Adventure; mine?: Review; onDone: () => void }) {
  const qc = useQueryClient();
  const { dogs } = useActiveDog();
  const [f, setF] = useState<ReviewIn>({
    rating: mine?.rating ?? 0, text: mine?.text ?? "", tip: mine?.tip ?? "",
    dog_id: dogs.find((d) => d.name === mine?.dog_name)?.id ?? null,
  });
  const names = Object.fromEntries(dogs.map((d) => [d.id, d.name]));
  const save = useMutation({
    mutationFn: () => apiPut<Review>(`/adventures/${adv.id}/reviews/mine`, f),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["reviews", adv.id] });
      toast.success("Thanks! Your review will appear once the Wild Hound team has checked it.");
      onDone();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <form className="grid gap-3 rounded-xl border border-tan bg-cream/40 p-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }} data-testid="review-form">
      <StarPicker value={f.rating} onChange={(rating) => setF({ ...f, rating })} />
      <div className="grid gap-1.5">
        <Label htmlFor="review-text">How was it?</Label>
        <Textarea id="review-text" maxLength={1500} placeholder="Parking, terrain, how your dog found it…" value={f.text}
          onChange={(e) => setF({ ...f, text: e.target.value })} data-testid="review-text-input" />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="review-tip">Top tip for other owners (optional)</Label>
        <Textarea id="review-tip" rows={2} maxLength={300} placeholder="e.g. Sheep in the top field, lead on after the stile" value={f.tip}
          onChange={(e) => setF({ ...f, tip: e.target.value })} data-testid="review-tip-input" />
      </div>
      {dogs.length > 0 && (
        <div className="grid gap-1.5">
          <Label>Walked with</Label>
          <Select value={f.dog_id ?? NONE} onValueChange={(v: string) => setF({ ...f, dog_id: v === NONE ? null : v })}>
            <SelectTrigger className="w-full sm:w-56" data-testid="review-dog-select"><SelectValue>{(v) => (v === NONE ? "Don't say" : names[v as string])}</SelectValue></SelectTrigger>
            <SelectContent>
              <SelectItem value={NONE}>Don't say</SelectItem>
              {dogs.map((d) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={!f.rating || save.isPending} data-testid="review-submit-button">{save.isPending ? "Sending…" : mine ? "Update review" : "Send review"}</Button>
        <Button type="button" variant="ghost" onClick={onDone} data-testid="review-form-cancel">Cancel</Button>
      </div>
      <p className="text-xs text-sage">Reviews are checked by the Wild Hound team before they're shown to other members.</p>
    </form>
  );
}

function ReviewItem({ r }: { r: Review }) {
  return (
    <li className="rounded-xl border border-tan bg-white p-3" data-testid={`review-${r.id}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Stars value={r.rating} />
        <b className="text-sm text-forest">{r.author_name}{r.dog_name && <span className="font-normal text-sage"> with {r.dog_name}</span>}</b>
        <span className="ml-auto text-xs text-sage">{format(new Date(r.created_at), "d MMM yyyy")}</span>
      </div>
      {r.mine && r.status !== "approved" && (
        <p className={cn("mt-1.5 inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold", r.status === "pending" ? "bg-[#F6EBD3] text-[#8A6418]" : "bg-brick/10 text-brick")}
          data-testid={`review-status-${r.id}`}>
          {r.status === "pending" ? "Waiting for approval — only you can see this" : `Not published${r.admin_note ? `: ${r.admin_note}` : ""}`}
        </p>
      )}
      {r.text && <p className="mt-2 whitespace-pre-line text-sm text-forest">{r.text}</p>}
      {r.tip && <p className="mt-2 flex gap-1.5 rounded-lg bg-moss-soft/60 px-2.5 py-1.5 text-sm text-forest"><Lightbulb className="mt-0.5 size-3.5 shrink-0" /> {r.tip}</p>}
    </li>
  );
}

export function ReviewsDialog({ adv, onClose }: { adv: Adventure; onClose: () => void }) {
  const qc = useQueryClient();
  const [writing, setWriting] = useState(false);
  const { data, isLoading, isError } = useQuery({ queryKey: ["reviews", adv.id], queryFn: () => apiGet<Review[]>(`/adventures/${adv.id}/reviews`) });
  const mine = data?.find((r) => r.mine);
  const del = useMutation({
    mutationFn: () => apiDelete(`/adventures/${adv.id}/reviews/mine`),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ["reviews", adv.id] }); await qc.invalidateQueries({ queryKey: ["adventures"] }); toast.success("Review removed"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const published = (data ?? []).filter((r) => r.status === "approved");
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg" data-testid="reviews-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">{adv.title}</DialogTitle>
          <DialogDescription className="flex items-center gap-2" data-testid="reviews-summary">
            {adv.rating_count ? <><Stars value={adv.rating_avg ?? 0} /> {adv.rating_avg} from {adv.rating_count} review{adv.rating_count > 1 ? "s" : ""}</> : "No reviews yet — be the first to share how it went."}
          </DialogDescription>
        </DialogHeader>
        {writing ? (
          <ReviewForm adv={adv} mine={mine} onDone={() => setWriting(false)} />
        ) : (
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setWriting(true)} data-testid="review-write-button">{mine ? "Edit my review" : "Write a review"}</Button>
            {mine && <Button variant="ghost" disabled={del.isPending} onClick={() => del.mutate()} data-testid="review-delete-button">Delete my review</Button>}
          </div>
        )}
        {isLoading && <div className="h-24 animate-pulse rounded-xl bg-cream" />}
        {isError && <p className="text-sm text-brick">Reviews couldn't load.</p>}
        <ul className="grid gap-2" data-testid="reviews-list">
          {mine && mine.status !== "approved" && <ReviewItem r={mine} />}
          {published.map((r) => <ReviewItem key={r.id} r={r} />)}
        </ul>
      </DialogContent>
    </Dialog>
  );
}

export function ReviewsButton({ adv }: { adv: Adventure }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="inline-flex items-center gap-1.5 text-sm font-semibold text-forest hover:underline" data-testid={`adventure-reviews-${adv.id}`}>
        {adv.rating_count ? <><Stars value={adv.rating_avg ?? 0} /> {adv.rating_avg} ({adv.rating_count})</> : <><MessageSquareText className="size-3.5" /> Reviews</>}
      </button>
      {open && <ReviewsDialog adv={adv} onClose={() => setOpen(false)} />}
    </>
  );
}
