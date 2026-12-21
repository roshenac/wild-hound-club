import { useSyncExternalStore, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

// Promise-based "accept the Terms" step shown before every checkout or booking.
let pending: ((ok: boolean) => void) | null = null;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

export function confirmTerms(): Promise<boolean> {
  pending?.(false);
  return new Promise((resolve) => {
    pending = resolve;
    emit();
  });
}

function settle(ok: boolean) {
  const r = pending;
  pending = null;
  emit();
  r?.(ok);
}

export function TermsDialogHost() {
  const open = useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, () => pending !== null);
  const [ticked, setTicked] = useState(false);
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) { setTicked(false); settle(false); } }}>
      <DialogContent data-testid="terms-dialog">
        <DialogHeader>
          <DialogTitle>Before you continue</DialogTitle>
          <DialogDescription>
            Bookings cancelled at least 48 hours before the start get a full refund; later cancellations aren't refunded.
          </DialogDescription>
        </DialogHeader>
        <label className="flex items-start gap-2.5 text-sm text-forest">
          <Checkbox className="mt-0.5" checked={ticked} onCheckedChange={(c) => setTicked(!!c)} data-testid="terms-accept-checkbox" />
          <span>
            I agree to the{" "}
            <Link to="/legal/terms" target="_blank" className="font-semibold underline" data-testid="terms-dialog-terms-link">Terms &amp; Conditions</Link>{" "}
            and have read the{" "}
            <Link to="/legal/privacy" target="_blank" className="font-semibold underline" data-testid="terms-dialog-privacy-link">Privacy Policy</Link>.
          </span>
        </label>
        <DialogFooter>
          <Button variant="ghost" onClick={() => { setTicked(false); settle(false); }} data-testid="terms-cancel-button">Cancel</Button>
          <Button disabled={!ticked} onClick={() => { setTicked(false); settle(true); }} data-testid="terms-continue-button">Continue</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
