import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock, XCircle } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { buttonVariants } from "@/components/ui/button";
import { apiGet, apiPost } from "@/lib/api";
import { clearCart } from "@/lib/payments";
import type { PaymentStatus } from "@/lib/types";

const DONE: Record<string, { title: string; body: string; to: string; cta: string }> = {
  membership: { title: "Welcome to the club!", body: "Your membership is active and every skill is now unlocked for your dogs.", to: "/skills", cta: "See your skills" },
  skill_unlock: { title: "Skill unlocked", body: "Your new skill is ready. Head to the skills page to start Level 1.", to: "/skills", cta: "Go to skills" },
  walk: { title: "You're booked on the walk", body: "Your place is confirmed and the walk's skill is now unlocked for your dog.", to: "/booking", cta: "See my bookings" },
  assessment: { title: "Assessment booked", body: "Your place is confirmed. We'll see you there!", to: "/booking", cta: "See my bookings" },
  shop: { title: "Order confirmed", body: "Thanks for your order! We'll let you know when it's dispatched.", to: "/shop/orders", cta: "View my orders" },
};

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh place-items-center bg-canvas px-4">
      <div className="w-full max-w-md rounded-[18px] border border-tan bg-white p-6 text-center shadow-[0_10px_40px_rgba(29,53,37,0.08)]">
        <BrandMark className="mx-auto mb-4" />
        {children}
      </div>
    </div>
  );
}

export function PaymentSuccess() {
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const [state, setState] = useState<"checking" | "paid" | "settingup" | "pending" | "failed" | "expired">("checking");
  const [kind, setKind] = useState("");
  const [confirmation, setConfirmation] = useState("");
  useEffect(() => {
    const id = params.get("session_id");
    let tries = 0;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      let data: PaymentStatus;
      try {
        data = await apiGet<PaymentStatus>(`/payments/status/${id}`);
      } catch {
        setState("pending");
        return;
      }
      setKind(data.kind);
      setConfirmation(data.confirmation ?? "");
      if (data.payment_status === "paid") {
        if (data.kind === "shop") clearCart();
        void qc.invalidateQueries();
        if (data.fulfilled) {
          setState("paid");
          return;
        }
        // paid, but still being set up (each status check retries the hand-over)
        setState("settingup");
        if (++tries < 15) timer = setTimeout(() => void poll(), 3000);
        return;
      }
      if (data.payment_status === "failed" || data.payment_status === "expired") {
        setState(data.payment_status);
        return;
      }
      if (++tries < 10) timer = setTimeout(() => void poll(), 2000);
      else setState("pending");
    };
    if (id) void poll();
    else setState("failed");
    return () => clearTimeout(timer);
  }, [params, qc]);

  const done = DONE[kind] ?? { title: "Payment received", body: "Thank you!", to: "/", cta: "Back to the app" };
  return (
    <Shell>
      <div data-testid="payment-success-page" data-state={state}>
        {state === "checking" && (
          <>
            <Clock className="mx-auto size-10 animate-pulse text-sage" />
            <h1 className="mt-3 text-2xl font-semibold text-forest">Confirming your payment…</h1>
            <p className="mt-2 text-sm text-sage">This only takes a moment.</p>
          </>
        )}
        {state === "settingup" && (
          <div data-testid="payment-setting-up">
            <Clock className="mx-auto size-10 animate-pulse text-sage" />
            <h1 className="mt-3 text-2xl font-semibold text-forest">Payment received — finishing setup</h1>
            <p className="mt-2 text-sm text-sage">
              We're still setting this up for you. It usually takes a few seconds; if it takes longer, we'll keep trying automatically and the Wild Hound team has been alerted. You won't be charged again.
            </p>
            <Link to="/" className={buttonVariants({ variant: "outline", className: "mt-5" })} data-testid="payment-settingup-continue">Back to the app</Link>
          </div>
        )}
        {state === "paid" && (
          <>
            <CheckCircle2 className="mx-auto size-10 text-forest" />
            <h1 className="mt-3 text-2xl font-semibold text-forest" data-testid="payment-success-title">{done.title}</h1>
            <p className="mt-2 text-sm text-sage">{done.body}</p>
            {confirmation && (
              <section className="mt-4 rounded-xl bg-cream p-4 text-left text-sm text-forest">
                <h2 className="font-semibold">Purchase confirmation</h2>
                <p className="mt-2 whitespace-pre-line break-words">{confirmation}</p>
                <a className="mt-3 inline-block underline" download="wild-hound-confirmation.txt"
                  href={`data:text/plain;charset=utf-8,${encodeURIComponent(confirmation)}`}>Save a copy</a>
              </section>
            )}
            {params.get("session_id")?.startsWith("admin-") && (
              <p className="mt-2 rounded-lg bg-[#F6EBD3] px-3 py-1.5 text-xs font-semibold text-[#8A6418]" data-testid="payment-admin-shortcut-note">Admin shortcut — no payment was taken.</p>
            )}
            <Link to={done.to} className={buttonVariants({ className: "mt-5" })} data-testid="payment-success-continue">
              {done.cta}
            </Link>
          </>
        )}
        {state === "pending" && (
          <>
            <Clock className="mx-auto size-10 text-sage" />
            <h1 className="mt-3 text-2xl font-semibold text-forest">Still processing</h1>
            <p className="mt-2 text-sm text-sage">We couldn't confirm payment yet. Check My Account or contact the club before trying again.</p>
          </>
        )}
        {(state === "failed" || state === "expired") && (
          <>
            <XCircle className="mx-auto size-10 text-brick" />
            <h1 className="mt-3 text-2xl font-semibold text-forest">Payment not completed</h1>
            <p className="mt-2 text-sm text-sage">Nothing was charged. You can try again whenever you're ready.</p>
            <Link to="/" className={buttonVariants({ variant: "outline", className: "mt-5" })} data-testid="payment-failed-home">
              Back to the app
            </Link>
          </>
        )}
      </div>
    </Shell>
  );
}

export function PaymentCancel() {
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const kind = params.get("kind");
  const bookingId = params.get("booking_id");
  const [releaseFailed, setReleaseFailed] = useState(false);
  const back = kind === "shop" ? "/shop" : kind === "walk" || kind === "assessment" ? "/booking" : "/skills";
  useEffect(() => {
    if (!bookingId || (kind !== "walk" && kind !== "assessment")) return;
    let current = true;
    apiPost(`/bookings/${kind}/${bookingId}/checkout-cancel`)
      .then(() => qc.invalidateQueries({ queryKey: ["bookings"] }))
      .catch(() => { if (current) setReleaseFailed(true); });
    return () => { current = false; };
  }, [bookingId, kind, qc]);
  return (
    <Shell>
      <div data-testid="payment-cancel-page">
        <h1 className="text-2xl font-semibold text-forest">Checkout cancelled</h1>
        <p className="mt-2 text-sm text-sage">No payment was taken. Your basket and choices are just as you left them.</p>
        {bookingId && !releaseFailed && <p className="mt-2 text-sm text-sage">Your unpaid event place is being released.</p>}
        {releaseFailed && <p className="mt-2 text-sm text-brick">We couldn't confirm the checkout cancellation yet. Refresh your bookings shortly.</p>}
        <Link to={back} className={buttonVariants({ className: "mt-5" })} data-testid="payment-cancel-back">
          Go back
        </Link>
      </div>
    </Shell>
  );
}
