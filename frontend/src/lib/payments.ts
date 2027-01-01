import { useSyncExternalStore } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet, apiPost } from "@/lib/api";
import { confirmTerms } from "@/components/TermsDialog";
import { TERMS_VERSION } from "@/pages/Legal";
import type { CartItem, CheckoutIn, CheckoutOut, PortalOut, Pricing } from "@/lib/types";

export const usePricing = () =>
  useQuery({ queryKey: ["pricing"], queryFn: () => apiGet<Pricing>("/payments/pricing"), staleTime: 5 * 60_000 });

/** Starts Stripe's hosted checkout. The server decides every amount; we only say what is being bought. */
export async function startCheckout(body: Omit<CheckoutIn, "origin_url" | "terms_version">): Promise<void> {
  const accepted = !body.admin_free && await confirmTerms(body.kind);
  if (!body.admin_free && !accepted) return;
  const res = await apiPost<CheckoutOut>("/payments/checkout", {
    ...body, origin_url: window.location.origin, terms_version: TERMS_VERSION,
    immediate_service: accepted && body.kind === "membership",
    digital_consent: accepted && body.kind === "skill_unlock",
  });
  window.location.href = res.checkout_url;
}

export async function openBillingPortal(portalTab: Window | null = null): Promise<void> {
  try {
    const res = await apiPost<PortalOut>("/payments/portal", { origin_url: window.location.origin });
    if (portalTab) portalTab.location.replace(res.url);
    else window.location.href = res.url;
  } catch (error) {
    portalTab?.close();
    throw error;
  }
}

// ---- basket (per browser) ----
const KEY = "whc.cart";
const EVENT = "whc-cart";
let raw: string | null = null;
let cached: CartItem[] = [];

export function cartItems(): CartItem[] {
  const r = localStorage.getItem(KEY);
  if (r !== raw) {
    raw = r;
    try {
      cached = r ? (JSON.parse(r) as CartItem[]) : [];
    } catch {
      cached = [];
    }
  }
  return cached;
}

function write(items: CartItem[]) {
  const clean = items.filter((i) => i.quantity > 0);
  if (clean.length) localStorage.setItem(KEY, JSON.stringify(clean));
  else localStorage.removeItem(KEY);
  window.dispatchEvent(new Event(EVENT));
}

const same = (i: CartItem, product_id: string, size?: string | null) => i.product_id === product_id && (i.size ?? null) === (size ?? null);

export function setCartQuantity(product_id: string, quantity: number, size?: string | null) {
  const items = cartItems().filter((i) => !same(i, product_id, size));
  write(quantity > 0 ? [...items, { product_id, quantity: Math.min(20, quantity), ...(size ? { size } : {}) }] : items);
}

export function addToCart(product_id: string, size?: string | null) {
  const cur = cartItems().find((i) => same(i, product_id, size))?.quantity ?? 0;
  setCartQuantity(product_id, cur + 1, size);
}

export const clearCart = () => write([]);

const subscribe = (cb: () => void) => {
  window.addEventListener(EVENT, cb);
  window.addEventListener("storage", cb);
  return () => {
    window.removeEventListener(EVENT, cb);
    window.removeEventListener("storage", cb);
  };
};
export const useCart = () => useSyncExternalStore(subscribe, cartItems);
