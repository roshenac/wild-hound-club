import { useEffect, useState } from "react";
import { AdminFreeButton } from "@/components/AdminShortcut";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { Minus, Plus, ShoppingBag } from "lucide-react";
import { toast } from "sonner";
import { Button, buttonVariants } from "@/components/ui/button";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiBlob, apiGet, errorMessage } from "@/lib/api";
import { gbp } from "@/lib/hooks";
import { addToCart, setCartQuantity, startCheckout, useCart, usePricing } from "@/lib/payments";
import type { Order, Product } from "@/lib/types";
import { cn } from "@/lib/utils";
import { CLUB_DOG } from "@/lib/photos";

const TEMP_RULES: Record<"shop" | "adventure", [RegExp, string][]> = {
  shop: [[/bandana|scarf/i, "mock-bandana"], [/tee|t-shirt|shirt|hoodie|jumper|hat|cap|apparel/i, "mock-tee"], [/treat|pouch|snack|chew/i, "mock-pouch"]],
  adventure: [[/beach|coast|sea|sand|dune|bay|lake|loch|tarn|reservoir|water/i, CLUB_DOG.lake], [/river|stream|beck|falls|waterfall/i, CLUB_DOG.river],
    [/wood|forest|trees|glen/i, CLUB_DOG.forest], [/cove|limestone|crag|rock|scar|gorge|cliff/i, CLUB_DOG.roots]],
};
function tempImage(kind: "shop" | "adventure", hint: string) {
  const hit = TEMP_RULES[kind].find(([re]) => re.test(hint));
  if (kind === "adventure") return { src: hit ? hit[1] : CLUB_DOG.lake, label: "Temp image" };
  const name = hit ? hit[1] : "shop-generic";
  return { src: `/temp/${name}.jpg`, label: name.startsWith("mock-") ? "Mock-up" : "Temp image" };
}

export function ProductImage({ fileId, alt, className, kind = "shop", hint = "", compact = false }: { fileId: string | null; alt: string; className?: string; kind?: "shop" | "adventure"; hint?: string; compact?: boolean }) {
  const { data, isError } = useQuery({ queryKey: ["admin-file", fileId], queryFn: () => apiBlob(`/files/${fileId}`), enabled: !!fileId, staleTime: Infinity, retry: false });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    const u = URL.createObjectURL(data);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [data]);
  if (fileId && !url && !isError) return <div className={cn("animate-pulse bg-cream", className)} />;
  const temp = tempImage(kind, `${alt} ${hint}`);
  if (!fileId || !url)
    return (
      <div className={cn("relative overflow-hidden bg-cream", className)} data-testid="temp-image">
        <img src={temp.src} alt={`${temp.label} of ${alt}`} loading="lazy" className={cn("size-full object-cover", temp.label !== "Mock-up" && "opacity-90 saturate-[.8]")} />
        {compact ? <span className="absolute inset-x-0 bottom-0 bg-forest/80 text-center text-[8px] font-bold text-white uppercase">{temp.label === "Mock-up" ? "Mock" : "Temp"}</span> : <span className="absolute bottom-2 left-2 rounded-md border border-dashed border-white/80 bg-forest/80 px-1.5 py-0.5 text-[10px] font-bold tracking-[0.12em] text-white uppercase backdrop-blur-sm">
          {temp.label}
        </span>}
      </div>
    );
  return <img src={url} alt={alt} className={cn("object-cover", className)} />;
}

const useProducts = () => useQuery({ queryKey: ["shop-products"], queryFn: () => apiGet<Product[]>("/shop/products") });

export default function Shop() {
  const { data: products, isError, isLoading } = useProducts();
  const { data: pricing } = usePricing();
  const cart = useCart();
  const byId = Object.fromEntries((products ?? []).map((p) => [p.id, p]));
  const lines = cart.filter((c) => byId[c.product_id]);
  const subtotal = lines.reduce((n, c) => n + byId[c.product_id].price_gbp * c.quantity, 0);
  const count = lines.reduce((n, c) => n + c.quantity, 0);
  const pay = useMutation({
    mutationFn: (admin_free: boolean) => startCheckout({ kind: "shop", items: lines, admin_free }),
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div>
      <PageHeader title="Wild Hound Shop" intro="Club kit for you and your hound. UK delivery." />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="grid content-start gap-4 sm:grid-cols-2" data-testid="shop-products">
          {isLoading && [0, 1].map((i) => <div key={i} className="h-72 animate-pulse rounded-[14px] bg-cream" />)}
          {isError && <EmptyState>The shop couldn't load. Please try again shortly.</EmptyState>}
          {products?.length === 0 && <EmptyState testId="shop-empty">New kit is on its way — check back soon.</EmptyState>}
          {products?.map((p, i) => {
            const inCart = cart.find((c) => c.product_id === p.id)?.quantity ?? 0;
            const soldOut = p.stock <= 0;
            return (
              <article key={p.id} style={{ animationDelay: `${i * 40}ms` }} className="flex animate-rise flex-col overflow-hidden rounded-[14px] border border-tan bg-white" data-testid={`shop-product-${p.id}`}>
                <ProductImage fileId={p.image_file_id} alt={p.name} className="aspect-[4/3] w-full" />
                <div className="flex flex-1 flex-col p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-lg font-semibold text-forest">{p.name}</h3>
                    <span className="font-serif-num text-lg text-forest" data-testid={`shop-price-${p.id}`}>{gbp(p.price_gbp)}</span>
                  </div>
                  <p className="mt-1 text-sm text-sage">{p.description}</p>
                  <p className={cn("mt-2 text-xs", soldOut ? "text-brick" : p.stock <= 5 ? "text-brick/80" : "text-sage")} data-testid={`shop-stock-${p.id}`}>
                    {soldOut ? "Sold out" : p.stock <= 5 ? `Only ${p.stock} left` : "In stock"}
                  </p>
                  <Button
                    className="mt-auto self-start"
                    variant={inCart ? "outline" : "default"}
                    disabled={soldOut || inCart >= p.stock}
                    onClick={() => {
                      addToCart(p.id);
                      toast.success(`${p.name} added to your basket`);
                    }}
                    data-testid={`shop-add-${p.id}`}
                  >
                    <Plus className="size-4" /> {inCart ? `Add another (${inCart})` : "Add to basket"}
                  </Button>
                </div>
              </article>
            );
          })}
        </div>

        <Panel title="Your basket" className="h-fit lg:sticky lg:top-24" testId="shop-basket">
          {lines.length === 0 ? (
            <p className="flex items-center gap-2 text-sm text-sage" data-testid="shop-basket-empty">
              <ShoppingBag className="size-4" /> Your basket is empty.
            </p>
          ) : (
            <>
              <ul className="grid gap-3">
                {lines.map((c) => {
                  const p = byId[c.product_id];
                  return (
                    <li key={c.product_id} className="flex items-center gap-2" data-testid={`shop-basket-line-${c.product_id}`}>
                      <span className="min-w-0 flex-1 truncate text-sm text-forest">{p.name}</span>
                      <Button size="icon-sm" variant="outline" aria-label="One fewer" onClick={() => setCartQuantity(c.product_id, c.quantity - 1)} data-testid={`shop-basket-minus-${c.product_id}`}>
                        <Minus className="size-3.5" />
                      </Button>
                      <span className="w-5 text-center text-sm" data-testid={`shop-basket-qty-${c.product_id}`}>{c.quantity}</span>
                      <Button size="icon-sm" variant="outline" aria-label="One more" disabled={c.quantity >= p.stock} onClick={() => setCartQuantity(c.product_id, c.quantity + 1)} data-testid={`shop-basket-plus-${c.product_id}`}>
                        <Plus className="size-3.5" />
                      </Button>
                    </li>
                  );
                })}
              </ul>
              <dl className="mt-4 grid gap-1 border-t border-tan pt-3 text-sm">
                <div className="flex justify-between"><dt className="text-sage">Subtotal ({count})</dt><dd data-testid="shop-subtotal">{gbp(subtotal)}</dd></div>
                <div className="flex justify-between"><dt className="text-sage">UK delivery</dt><dd data-testid="shop-delivery">{gbp(pricing?.delivery_gbp)}</dd></div>
                <div className="flex justify-between font-semibold text-forest"><dt>Total</dt><dd data-testid="shop-total">{gbp(subtotal + (pricing?.delivery_gbp ?? 0))}</dd></div>
              </dl>
              <Button className="mt-4 w-full" disabled={pay.isPending || pricing?.payments_ready === false} onClick={() => pay.mutate(false)} data-testid="shop-checkout-button">
                {pay.isPending && !pay.variables ? "Opening secure checkout…" : "Checkout securely"}
              </Button>
              <AdminFreeButton label="place order free" pending={pay.isPending && pay.variables} onClick={() => pay.mutate(true)} testId="shop-admin-free-checkout" className="mt-2 w-full" />
              <p className="mt-2 text-xs text-sage">You'll add your UK delivery address on Stripe's secure payment page.</p>
            </>
          )}
        </Panel>
      </div>
    </div>
  );
}

const ORDER_LABEL: Record<Order["status"], string> = { paid: "Paid", processing: "Processing", dispatched: "Dispatched", fulfilled: "Delivered", cancelled: "Cancelled" };

export function MyOrders() {
  const { data: orders, isError } = useQuery({ queryKey: ["my-orders"], queryFn: () => apiGet<Order[]>("/shop/orders") });
  return (
    <div>
      <Link to="/shop" className="mb-3 inline-block text-sm text-sage hover:text-forest" data-testid="orders-back-link">← Back to shop</Link>
      <PageHeader title="My Orders" />
      {isError && <EmptyState>Orders couldn't load.</EmptyState>}
      {orders?.length === 0 && <EmptyState testId="orders-empty">No orders yet.</EmptyState>}
      <div className="grid gap-3">
        {orders?.map((o) => (
          <Panel key={o.id} testId={`order-${o.id}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm text-sage">{format(new Date(o.created_at), "d MMM yyyy")}</span>
              <span className="rounded-full bg-cream px-2.5 py-0.5 text-xs font-semibold text-forest" data-testid={`order-status-${o.id}`}>{ORDER_LABEL[o.status]}</span>
            </div>
            <ul className="mt-2 text-sm text-forest">
              {o.lines.map((l) => (
                <li key={l.product_id}>{l.quantity}× {l.name}</li>
              ))}
            </ul>
            <p className="mt-2 text-sm font-semibold text-forest">Total {gbp(o.total_gbp)}</p>
            {o.note && <p className="mt-1 text-xs text-sage">{o.note}</p>}
          </Panel>
        ))}
      </div>
    </div>
  );
}
