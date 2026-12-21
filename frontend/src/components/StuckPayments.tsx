import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { AlertTriangle, RotateCw } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { apiGet, apiPost, errorMessage } from "@/lib/api";
import type { PaymentStatus, StuckPayment } from "@/lib/types";

const KIND: Record<string, string> = { membership: "Membership", skill_unlock: "Skill unlock", walk: "Hill walk", assessment: "Assessment", shop: "Shop order" };

/** Paid checkouts where the member hasn't received what they bought. Hidden when there are none. */
export function StuckPayments() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["admin-stuck-payments"], queryFn: () => apiGet<StuckPayment[]>("/admin/payments/stuck"), refetchInterval: 60_000 });
  const retry = useMutation({
    mutationFn: (sid: string) => apiPost<PaymentStatus>(`/admin/payments/${sid}/retry`),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ["admin-stuck-payments"] }); toast.success("Done — the member now has what they paid for"); },
    onError: async (e) => { await qc.invalidateQueries({ queryKey: ["admin-stuck-payments"] }); toast.error(errorMessage(e)); },
  });
  if (!data?.length) return null;
  return (
    <section className="mb-6 rounded-[14px] border-2 border-brick/40 bg-brick/5 p-4" data-testid="admin-stuck-payments">
      <h2 className="flex items-center gap-2 font-heading text-lg font-semibold text-brick">
        <AlertTriangle className="size-5" /> Payments needing attention ({data.length})
      </h2>
      <p className="mt-1 text-sm text-sage">
        These members paid but didn't receive what they bought yet. The app retries automatically every 10 minutes; you can retry now, or refund them in Stripe.
      </p>
      <ul className="mt-3 grid gap-2">
        {data.map((p) => (
          <li key={p.session_id} className="flex flex-wrap items-center gap-3 rounded-xl border border-tan bg-white p-3" data-testid={`admin-stuck-${p.session_id}`}>
            <div className="min-w-0 flex-1 text-sm">
              <b className="text-forest">{KIND[p.kind] ?? p.kind}</b> · £{p.amount_gbp.toFixed(2)} · {p.member_name || p.member_email}
              <div className="truncate text-xs text-sage">
                {p.description}{p.paid_at ? ` · paid ${format(new Date(p.paid_at), "d MMM HH:mm")}` : ""} · {p.attempts} attempt{p.attempts === 1 ? "" : "s"}
                {p.error && <span className="text-brick"> · {p.error}</span>}
              </div>
            </div>
            <Button size="sm" variant="outline" disabled={retry.isPending} onClick={() => retry.mutate(p.session_id)} data-testid={`admin-stuck-retry-${p.session_id}`}>
              <RotateCw className="size-3.5" /> Retry now
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
