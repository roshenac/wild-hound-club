import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { apiGet, apiPost, errorMessage } from "@/lib/api";
import type { SignupStatus, WaitlistIn, WaitlistOut } from "@/lib/types";

export const useSignupStatus = () =>
  useQuery({ queryKey: ["signup-status"], queryFn: () => apiGet<SignupStatus>("/signup-status"), staleTime: 60_000 });

/** Interest form shown while new sign-ups are closed. Works without an account. */
export function WaitlistForm({ email = "", name = "" }: { email?: string; name?: string }) {
  const [f, setF] = useState<WaitlistIn>({ name, email, postcode: "", dogs: "", interests: "" });
  const [done, setDone] = useState<WaitlistOut | null>(null);
  const join = useMutation({
    mutationFn: () => apiPost<WaitlistOut>("/waitlist", f),
    onSuccess: setDone,
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (done)
    return (
      <div className="flex max-w-sm items-start gap-3 rounded-xl bg-moss-soft/60 p-4 text-forest" data-testid="waitlist-done">
        <CheckCircle2 className="mt-0.5 size-5 shrink-0" />
        <div>
          <b>{done.already ? "You're already on the list — details updated." : "You're on the waiting list!"}</b>
          <p className="text-sm text-sage">We'll email {f.email} as soon as new places open.</p>
        </div>
      </div>
    );
  return (
    <form className="grid w-full max-w-sm gap-3 rounded-2xl border border-tan bg-white p-5 shadow-sm" onSubmit={(e) => { e.preventDefault(); join.mutate(); }}
      data-testid="waitlist-form">
      <div>
        <h1 className="font-heading text-2xl text-forest">Join the waiting list</h1>
        <p className="mt-1 text-sm text-sage">New memberships are paused for now. Leave your details and we'll let you know as soon as places open.</p>
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="wl-name">Your name</Label>
        <Input id="wl-name" required maxLength={80} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="waitlist-name-input" />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="wl-email">Email</Label>
        <Input id="wl-email" type="email" required maxLength={200} value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} data-testid="waitlist-email-input" />
      </div>
      <div className="grid grid-cols-[110px_1fr] gap-3">
        <div className="grid gap-1.5">
          <Label htmlFor="wl-postcode">Postcode</Label>
          <Input id="wl-postcode" maxLength={10} placeholder="Optional" value={f.postcode} onChange={(e) => setF({ ...f, postcode: e.target.value })} data-testid="waitlist-postcode-input" />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="wl-dogs">Your dog(s)</Label>
          <Input id="wl-dogs" maxLength={200} placeholder="e.g. Bramble, 2yo spaniel" value={f.dogs} onChange={(e) => setF({ ...f, dogs: e.target.value })} data-testid="waitlist-dogs-input" />
        </div>
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="wl-interests">What are you most interested in? (optional)</Label>
        <Textarea id="wl-interests" rows={2} maxLength={500} placeholder="Recall training, hill walks, finding a pack…" value={f.interests}
          onChange={(e) => setF({ ...f, interests: e.target.value })} data-testid="waitlist-interests-input" />
      </div>
      <Button type="submit" disabled={join.isPending} data-testid="waitlist-submit-button">{join.isPending ? "Joining…" : "Join the waiting list"}</Button>
    </form>
  );
}
