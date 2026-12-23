import { useSyncExternalStore, useState } from "react";
import type { CheckoutKind } from "@/lib/types";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

// Promise-based "accept the Terms" step shown before every checkout or booking.
type Purchase = CheckoutKind | "booking";
const descriptions: Record<Purchase, string> = {
  membership: "Membership costs £35 a month and renews automatically. Stop renewal in My Account. To request a cooling-off refund, contact the club within 14 days of joining.",
  skill_unlock: "This is a one-off payment of £4.99 to unlock this skill for your selected dog.",
  shop: "You can review your order total, including delivery, before you pay.",
  booking: "Cancel at least 48 hours before the start for a full refund. Later cancellations are normally non-refundable. Your statutory rights still apply.",
};

const immediate: Partial<Record<Purchase, string>> = {
  membership: "I request immediate membership access during the 14-day cancellation period. If I cancel during that period, I may owe a proportionate amount for services provided.",
  skill_unlock: "I consent to immediate supply of this digital skill and acknowledge that I lose my 14-day right to cancel once supply begins.",
};

let pending: { kind: Purchase; resolve: (ok: boolean) => void } | null = null;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

export function confirmTerms(kind: Purchase): Promise<boolean> {
  pending?.resolve(false);
  return new Promise((resolve) => {
    pending = { kind, resolve };
    emit();
  });
}

function settle(ok: boolean) {
  const r = pending;
  pending = null;
  emit();
  r?.resolve(ok);
}

export function TermsDialogHost() {
  const current = useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, () => pending);
  // A second checkout must never inherit either choice from the previous one.
  const [agreed, setAgreed] = useState<typeof current>(null);
  const [requested, setRequested] = useState<typeof current>(null);
  const ticked = !!current && agreed === current;
  const extra = current && immediate[current.kind];
  const ready = ticked && (!extra || requested === current);
  return (
    <Dialog open={!!current} onOpenChange={(o) => { if (!o) { settle(false); } }}>
      <DialogContent data-testid="terms-dialog">
        <DialogHeader>
          <DialogTitle>Before you continue</DialogTitle>
          <DialogDescription>
            {current && descriptions[current.kind]}
          </DialogDescription>
        </DialogHeader>
        <label className="flex items-start gap-2.5 text-sm text-forest">
          <Checkbox className="mt-0.5" checked={ticked} onCheckedChange={(c) => setAgreed(c === true ? current : null)} data-testid="terms-accept-checkbox" />
          <span>
            I agree to the{" "}
            <Link to="/legal/terms" target="_blank" className="font-semibold underline" data-testid="terms-dialog-terms-link">Terms &amp; Conditions</Link>{" "}
            and have read the{" "}
            <Link to="/legal/privacy" target="_blank" className="font-semibold underline" data-testid="terms-dialog-privacy-link">Privacy Policy</Link>.
          </span>
        </label>
        {extra && (
          <label className="flex items-start gap-2.5 text-sm text-forest">
            <Checkbox className="mt-0.5" checked={requested === current}
              onCheckedChange={(c) => setRequested(c === true ? current : null)} data-testid="terms-immediate-checkbox" />
            <span>{extra}</span>
          </label>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={() => { settle(false); }} data-testid="terms-cancel-button">Cancel</Button>
          <Button disabled={!ready} onClick={() => { if (ready) settle(true); }} data-testid="terms-continue-button">Continue</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
