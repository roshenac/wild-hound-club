import { useEffect, useState } from "react";
import { AdminFreeButton } from "@/components/AdminShortcut";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { Lock, Minus, Plus, Search, ShoppingBag } from "lucide-react";
import { toast } from "sonner";
import { Button, buttonVariants } from "@/components/ui/button";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiBlob, apiGet, errorMessage } from "@/lib/api";
import { gbp, useMe } from "@/lib/hooks";
import { addToCart, setCartQuantity, startCheckout, useCart, usePricing } from "@/lib/payments";
import type { Order, Product } from "@/lib/types";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { cn } from "@/lib/utils";
import { CLUB_DOG } from "@/lib/photos";

const TEMP_RULES: Record<"shop" | "adventure", [RegExp, string][]> = {
  shop: [[/sun ?cap|sun ?hat|baseball cap/i, "mock-suncap"], [/hoodie|jumper|sweat/i, "mock-hoodie"], [/beanie|hat\b|cap\b/i, "mock-beanie"], [/mug|cup/i, "mock-mug"], [/sticker/i, "mock-sticker"], [/bottle|flask/i, "mock-bottle"],
    [/journal|notebook/i, "mock-journal"], [/book|guide/i, "mock-skills-book"],
    [/bandana|scarf/i, "mock-bandana"], [/tee|t-shirt|shirt|apparel/i, "mock-tee"], [/treat|pouch|snack|chew/i, "mock-pouch"]],
  adventure: [[/beach|coast|sea|sand|dune|bay|lake|loch|tarn|reservoir|water/i, CLUB_DOG.lake], [/river|stream|beck|falls|waterfall/i, CLUB_DOG.river],
    [/wood|forest|trees|glen/i, CLUB_DOG.forest], [/cove|limestone|crag|rock|scar|gorge|cliff/i, CLUB_DOG.roots]],
};
function tempImage(kind: "shop" | "adventure", hint: string) {
  const hit = TEMP_RULES[kind].find(([re]) => re.test(hint));
  if (kind === "adventure") return { src: hit ? hit[1] : CLUB_DOG.lake, label: "Temp image" };
  const name = hit ? hit[1] : "shop-generic";
  return { src: `/temp/${name}.jpg`, label: name.startsWith("mock-") ? "Mock-up" : "Temp image" };
}

export function ProductImage({ fileId, alt, className, kind = "shop", hint = "", compact = false, design }: { fileId: string | null; alt: string; className?: string; kind?: "shop" | "adventure"; hint?: string; compact?: boolean; design?: string }) {
  const { data, isError } = useQuery({ queryKey: ["admin-file", fileId], queryFn: () => apiBlob(`/files/${fileId}`), enabled: !!fileId, staleTime: Infinity, retry: false });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    const u = URL.createObjectURL(data);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [data]);
  if (fileId && !url && !isError) return <div className={cn("animate-pulse bg-cream", className)} />;
  const temp = design ? { src: design, label: "Patch design" } : tempImage(kind, `${alt} ${hint}`);
  if (!fileId || !url)
    return (
      <div className={cn("relative overflow-hidden bg-cream", className)} data-testid="temp-image">
        <img src={temp.src} alt={`${temp.label} of ${alt}`} loading="lazy" className={cn("size-full", design ? "object-contain p-6" : "object-cover", temp.label === "Temp image" && "opacity-90 saturate-[.8]")} />
        {compact ? <span className="absolute inset-x-0 bottom-0 bg-forest/80 text-center text-[8px] font-bold text-white uppercase">{temp.label === "Mock-up" ? "Mock" : "Temp"}</span> : <span className="absolute bottom-2 left-2 rounded-md border border-dashed border-white/80 bg-forest/80 px-1.5 py-0.5 text-[10px] font-bold tracking-[0.12em] text-white uppercase backdrop-blur-sm">
          {temp.label}
        </span>}
      </div>
    );
  return <img src={url} alt={alt} className={cn("object-cover", className)} />;
}

function ProductCard({ p, i, member }: { p: Product; i: number; member: boolean }) {
  const cart = useCart();
  const sized = Object.keys(p.sizes).length > 0;
  const [size, setSize] = useState<string | null>(null);
  const left = sized ? (size ? p.sizes[size] ?? 0 : p.stock) : p.stock;
  const inCart = cart.filter((c) => c.product_id === p.id && (!sized || c.size === size)).reduce((n, c) => n + c.quantity, 0);
  const soldOut = p.stock <= 0;
  const locked = p.members_only && !member;
  return (
    <article style={{ animationDelay: `${i * 40}ms` }} className="relative flex animate-rise flex-col overflow-hidden rounded-[14px] border border-tan bg-white" data-testid={`shop-product-${p.id}`}>
      <ProductImage fileId={p.image_file_id} alt={p.name} className={cn("aspect-[4/3] w-full", !p.can_buy && "[&_img]:opacity-45 [&_img]:grayscale")}
        design={p.requires_skill ? `/badges/skill-${p.requires_skill}.png` : undefined} />
      {p.members_only && (
        <span className="absolute top-3 right-3 inline-flex items-center gap-1 rounded-full bg-forest px-2.5 py-1 text-[11px] font-semibold text-cream shadow" data-testid={`shop-members-only-${p.id}`}>
          <Lock className="size-3" /> Members only
        </span>
      )}
      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="text-lg font-semibold text-forest">{p.name}</h3>
          <span className="font-serif-num text-lg text-forest" data-testid={`shop-price-${p.id}`}>{gbp(p.price_gbp)}</span>
        </div>
        <p className="mt-1 text-sm text-sage">{p.description}</p>
        {sized && (
          <div className="mt-3 flex flex-wrap gap-1.5" role="radiogroup" aria-label="Size" data-testid={`shop-sizes-${p.id}`}>
            {Object.entries(p.sizes).map(([s, n]) => (
              <button key={s} type="button" role="radio" aria-checked={size === s} disabled={n <= 0} onClick={() => setSize(s)}
                className={cn("min-w-10 rounded-md border px-2 py-1 text-sm font-semibold transition-[background-color,color,border-color,transform] active:scale-95 disabled:cursor-not-allowed disabled:line-through disabled:opacity-40",
                  size === s ? "border-forest bg-forest text-cream" : "border-tan bg-white text-forest hover:border-forest/50")}
                data-testid={`shop-size-${p.id}-${s}`}>{s}</button>
            ))}
          </div>
        )}
        <p className={cn("mt-2 text-xs", soldOut || left <= 0 ? "text-brick" : left <= 5 ? "text-brick/80" : "text-sage")} data-testid={`shop-stock-${p.id}`}>
          {soldOut ? "Sold out" : sized && !size ? "Choose a size" : left <= 0 ? `Size ${size} sold out` : left <= 5 ? `Only ${left} left${size ? ` in ${size}` : ""}` : "In stock"}
        </p>
        {!p.can_buy ? (
          <Link to={`/skills/${p.requires_skill}`} className={buttonVariants({ variant: "outline", className: "mt-auto self-start" })} data-testid={`shop-patch-locked-${p.id}`}>
            <Lock className="size-4" /> Pass the skill to unlock
          </Link>
        ) : locked ? (
          <Link to="/account" className={buttonVariants({ variant: "outline", className: "mt-auto self-start" })} data-testid={`shop-join-${p.id}`}>
            <Lock className="size-4" /> Become a member to buy
          </Link>
        ) : (
          <Button className="mt-auto self-start" variant={inCart ? "outline" : "default"}
            disabled={soldOut || (sized && !size) || inCart >= left}
            onClick={() => { addToCart(p.id, sized ? size : null); toast.success(`${p.name}${size ? ` (${size})` : ""} added to your basket`); }}
            data-testid={`shop-add-${p.id}`}>
            <Plus className="size-4" /> {inCart ? `Add another (${inCart})` : "Add to basket"}
          </Button>
        )}
      </div>
    </article>
  );
}

const useProducts = () => useQuery({ queryKey: ["shop-products"], queryFn: () => apiGet<Product[]>("/shop/products") });

const CATEGORIES: { key: string; label: string; test: (p: Product) => boolean }[] = [
  { key: "all", label: "All", test: () => true },
  { key: "clothing", label: "Clothing", test: (p) => !p.requires_skill && /tee|shirt|hoodie|beanie|cap|hat|jumper/i.test(p.name) },
  { key: "dog", label: "For your dog", test: (p) => !p.requires_skill && /bandana|pouch|lead|collar|bowl|treat/i.test(p.name) },
  { key: "kit", label: "Drinkware & kit", test: (p) => !p.requires_skill && /mug|bottle|flask|sticker/i.test(p.name) },
  { key: "books", label: "Books & journals", test: (p) => !p.requires_skill && /book|journal|guide/i.test(p.name) },
  { key: "patches", label: "Skill patches", test: (p) => !!p.requires_skill },
];

export default function Shop() {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("all");
  const [inStock, setInStock] = useState(false);
  const { data: products, isError, isLoading } = useProducts();
  const { data: pricing } = usePricing();
  const cart = useCart();
  const { data: me } = useMe();
  const term = q.trim().toLowerCase();
  const catTest = CATEGORIES.find((c) => c.key === cat)!.test;
  const visible = (products ?? []).filter((p) => catTest(p) && (!inStock || p.stock > 0)
    && (!term || `${p.name} ${p.description}`.toLowerCase().includes(term)));
  const patches = visible.filter((p) => p.requires_skill);
  const allPatches = (products ?? []).filter((p) => p.requires_skill);
  const byId = Object.fromEntries((products ?? []).map((p) => [p.id, p]));
  // drop basket lines for removed products, members-only items once membership ends, or sizes no longer sold
  const lines = cart.filter((c) => {
    const p = byId[c.product_id];
    return p && p.can_buy && (!p.members_only || me?.membership_status === "active") && (Object.keys(p.sizes).length ? !!c.size && c.size in p.sizes : !c.size);
  });
  const subtotal = lines.reduce((n, c) => n + byId[c.product_id].price_gbp * c.quantity, 0);
  const count = lines.reduce((n, c) => n + c.quantity, 0);
  const pay = useMutation({
    mutationFn: (admin_free: boolean) => startCheckout({ kind: "shop", items: lines, admin_free }),
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div>
      <PageHeader title="Wild Hound Shop" intro="Club kit for you and your hound. UK delivery." />
      <div className="mb-4 flex flex-wrap items-center gap-2" data-testid="shop-filters">
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-sage" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search the shop" aria-label="Search the shop" className="pl-8" data-testid="shop-search-input" />
        </div>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Category">
          {CATEGORIES.map((c) => (
            <button key={c.key} type="button" onClick={() => setCat(c.key)} aria-pressed={cat === c.key}
              className={cn("rounded-full border px-3 py-1 text-xs font-semibold transition-[background-color,color,border-color] duration-150",
                cat === c.key ? "border-forest bg-forest text-cream" : "border-tan bg-white text-forest hover:border-forest/50")}
              data-testid={`shop-category-${c.key}`}>{c.label}</button>
          ))}
        </div>
        <label className="ml-auto flex items-center gap-2 text-xs text-forest">
          <Checkbox checked={inStock} onCheckedChange={(c) => setInStock(!!c)} data-testid="shop-in-stock-checkbox" /> In stock only
        </label>
      </div>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="grid content-start gap-4 sm:grid-cols-2" data-testid="shop-products">
          {isLoading && [0, 1].map((i) => <div key={i} className="h-72 animate-pulse rounded-[14px] bg-cream" />)}
          {isError && <EmptyState>The shop couldn't load. Please try again shortly.</EmptyState>}
          {products?.length === 0 && <EmptyState testId="shop-empty">New kit is on its way — check back soon.</EmptyState>}
          {!!products?.length && visible.length === 0 && (
            <div className="sm:col-span-2"><EmptyState testId="shop-no-results">Nothing matches that search. Try another word or category.</EmptyState></div>
          )}
          {visible.filter((p) => !p.requires_skill).map((p, i) => <ProductCard key={p.id} p={p} i={i} member={me?.membership_status === "active"} />)}
          {!!patches.length && (
            <div className="mt-4 sm:col-span-2" data-testid="shop-patches-section">
              <h2 className="font-heading text-2xl font-semibold text-forest">Skill patches</h2>
              <p className="text-sm text-sage" data-testid="shop-patches-intro">
                Sew-on versions of your skill badges. Each one unlocks when one of your dogs passes that skill · {allPatches.filter((p) => p.can_buy).length} of {allPatches.length} unlocked.
              </p>
            </div>
          )}
          {[...patches].sort((a, b) => Number(b.can_buy) - Number(a.can_buy)).map((p, i) => <ProductCard key={p.id} p={p} i={i} member={me?.membership_status === "active"} />)}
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
                  const id = c.size ? `${c.product_id}-${c.size}` : c.product_id;
                  const max = c.size ? p.sizes[c.size] ?? 0 : p.stock;
                  return (
                    <li key={id} className="flex items-center gap-2" data-testid={`shop-basket-line-${id}`}>
                      <span className="min-w-0 flex-1 truncate text-sm text-forest">{p.name}{c.size && <b className="ml-1 rounded bg-cream px-1.5 text-xs">{c.size}</b>}</span>
                      <Button size="icon-sm" variant="outline" aria-label="One fewer" onClick={() => setCartQuantity(c.product_id, c.quantity - 1, c.size)} data-testid={`shop-basket-minus-${id}`}>
                        <Minus className="size-3.5" />
                      </Button>
                      <span className="w-5 text-center text-sm" data-testid={`shop-basket-qty-${id}`}>{c.quantity}</span>
                      <Button size="icon-sm" variant="outline" aria-label="One more" disabled={c.quantity >= max} onClick={() => setCartQuantity(c.product_id, c.quantity + 1, c.size)} data-testid={`shop-basket-plus-${id}`}>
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

const ORDER_LABEL: Record<Order["status"], string> = { paid: "Paid", processing: "Processing", dispatched: "Dispatched", fulfilled: "Delivered", cancelled: "Cancelled", refunded: "Refunded" };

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
                <li key={`${l.product_id}-${l.size}`}>{l.quantity}× {l.name}</li>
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
