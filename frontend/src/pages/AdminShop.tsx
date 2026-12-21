import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { AlertTriangle, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, Panel } from "@/components/ui-kit";
import { apiDelete, apiGet, apiPatch, apiPost, apiPut, errorMessage } from "@/lib/api";
import { gbp } from "@/lib/hooks";
import { usePricing } from "@/lib/payments";
import { ProductImage } from "@/pages/Shop";
import type { AdminFile, Order, OrderStatus, Product, ProductIn } from "@/lib/types";
import { SIZES } from "@/lib/types";

const NONE = "__none__";
const STATUSES: OrderStatus[] = ["paid", "processing", "dispatched", "fulfilled", "cancelled"];
const LABEL: Record<OrderStatus, string> = { paid: "Paid", processing: "Processing", dispatched: "Dispatched", fulfilled: "Delivered", cancelled: "Cancelled", refunded: "Refunded" };
const EMPTY: ProductIn = { name: "", description: "", price_gbp: 10, stock: 10, active: true, image_file_id: null, sizes: {}, members_only: false, requires_skill: null };

function ProductDialog({ product, onClose }: { product: Product | "new" | null; onClose: () => void }) {
  const qc = useQueryClient();
  const editing = product && product !== "new" ? product : null;
  const [f, setF] = useState<ProductIn>(editing ? { ...editing } : EMPTY);
  const sized = Object.keys(f.sizes).length > 0;
  const { data: files } = useQuery({ queryKey: ["admin-files"], queryFn: () => apiGet<AdminFile[]>("/admin/files"), enabled: !!product });
  const images = (files ?? []).filter((x) => x.content_type.startsWith("image/"));
  const save = useMutation({
    mutationFn: () => (editing ? apiPut<Product>(`/admin/shop/products/${editing.id}`, f) : apiPost<Product>("/admin/shop/products", f)),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-shop-products"] });
      await qc.invalidateQueries({ queryKey: ["shop-products"] });
      toast.success(editing ? "Product updated" : "Product added");
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const names = Object.fromEntries(images.map((x) => [x.id, x.name]));
  return (
    <Dialog open={!!product} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto" data-testid="admin-product-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">{editing ? "Edit product" : "New product"}</DialogTitle>
        </DialogHeader>
        <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <div className="grid gap-1.5">
            <Label htmlFor="p-name">Name</Label>
            <Input id="p-name" maxLength={100} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="admin-product-name-input" />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="p-desc">Description</Label>
            <Textarea id="p-desc" maxLength={1000} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} data-testid="admin-product-description-input" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-1.5">
              <Label htmlFor="p-price">Price (£)</Label>
              <Input id="p-price" type="number" step="0.01" min={0.5} value={f.price_gbp} onChange={(e) => setF({ ...f, price_gbp: Number(e.target.value) })} data-testid="admin-product-price-input" />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="p-stock">Stock{sized ? " (total of sizes)" : ""}</Label>
              <Input id="p-stock" type="number" min={0} disabled={sized} value={sized ? Object.values(f.sizes).reduce((a, b) => a + b, 0) : f.stock}
                onChange={(e) => setF({ ...f, stock: Number(e.target.value) })} data-testid="admin-product-stock-input" />
            </div>
          </div>
          <div className="grid gap-2 rounded-lg border border-dashed border-tan p-2.5">
            <label className="flex items-center gap-2 text-sm text-forest">
              <Checkbox checked={sized} onCheckedChange={(c) => setF({ ...f, sizes: c ? Object.fromEntries(SIZES.map((z) => [z, 0])) : {} })} data-testid="admin-product-sized-checkbox" />
              Sold in sizes (buyers pick XS–XXL)
            </label>
            {sized && (
              <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                {SIZES.map((z) => (
                  <div key={z} className="grid gap-1">
                    <Label htmlFor={`p-size-${z}`} className="text-xs">{z}</Label>
                    <Input id={`p-size-${z}`} type="number" min={0} value={f.sizes[z] ?? 0}
                      onChange={(e) => setF({ ...f, sizes: { ...f.sizes, [z]: Math.max(0, Number(e.target.value)) } })} data-testid={`admin-product-size-${z}-input`} />
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="grid gap-1.5">
            <Label>Photo (from Content &amp; files)</Label>
            <Select value={f.image_file_id ?? NONE} onValueChange={(v: string) => setF({ ...f, image_file_id: v === NONE ? null : v })}>
              <SelectTrigger className="w-full" data-testid="admin-product-image-select">
                <SelectValue>{(v) => (v === NONE ? "No photo" : (names[v as string] ?? "Photo"))}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NONE}>No photo</SelectItem>
                {images.map((x) => (
                  <SelectItem key={x.id} value={x.id}>{x.name}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <label className="flex items-center gap-2 text-sm text-forest">
            <Checkbox checked={f.active} onCheckedChange={(c) => setF({ ...f, active: !!c })} data-testid="admin-product-active-checkbox" /> Show in the shop
          </label>
          <label className="flex items-center gap-2 text-sm text-forest">
            <Checkbox checked={f.members_only} onCheckedChange={(c) => setF({ ...f, members_only: !!c })} data-testid="admin-product-members-only-checkbox" /> Members only (non-members see it but can't buy)
          </label>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} data-testid="admin-product-cancel-button">Cancel</Button>
            <Button type="submit" disabled={save.isPending || !f.name.trim()} data-testid="admin-product-save-button">{save.isPending ? "Saving…" : "Save product"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function OrderRow({ o }: { o: Order }) {
  const qc = useQueryClient();
  const [note, setNote] = useState(o.note);
  const update = useMutation({
    mutationFn: (status: OrderStatus) => apiPatch(`/admin/shop/orders/${o.id}`, { status, note }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-shop-orders"] });
      toast.success("Order updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <li className="grid gap-2 rounded-xl border border-tan p-3" data-testid={`admin-order-${o.id}`}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <b className="text-forest">{o.customer_name || o.customer_email}</b>
        <span className="text-sage">{o.customer_email}</span>
        <span className="ml-auto text-sage">{format(new Date(o.created_at), "dd/MM/yyyy HH:mm")}</span>
      </div>
      <div className="text-sm text-forest">{o.lines.map((l) => `${l.quantity}× ${l.name}`).join(", ")} · <b>{gbp(o.total_gbp)}</b></div>
      <div className="text-xs text-sage">Deliver to: {o.address || "—"}</div>
      {o.stock_issue && (
        <div className="flex items-center gap-1.5 text-xs text-brick" data-testid={`admin-order-stock-issue-${o.id}`}>
          <AlertTriangle className="size-3.5" /> Stock ran out while this order was paid — check before dispatching.
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Select value={o.status} onValueChange={(v: string) => update.mutate(v as OrderStatus)}>
          <SelectTrigger size="sm" className="w-36" data-testid={`admin-order-status-${o.id}`}>
            <SelectValue>{(v) => LABEL[v as OrderStatus]}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {STATUSES.map((s) => (
              <SelectItem key={s} value={s}>{LABEL[s]}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Input className="h-8 min-w-0 flex-1" placeholder="Note for the member (e.g. tracking number)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} onBlur={() => note !== o.note && update.mutate(o.status)} data-testid={`admin-order-note-${o.id}`} />
      </div>
    </li>
  );
}

export function AdminShop() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<Product | "new" | null>(null);
  const { data: products } = useQuery({ queryKey: ["admin-shop-products"], queryFn: () => apiGet<Product[]>("/admin/shop/products") });
  const { data: orders, isError } = useQuery({ queryKey: ["admin-shop-orders"], queryFn: () => apiGet<Order[]>("/admin/shop/orders") });
  const { data: pricing } = usePricing();
  const [delivery, setDelivery] = useState<string>("");
  const remove = useMutation({
    mutationFn: (id: string) => apiDelete(`/admin/shop/products/${id}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-shop-products"] });
      await qc.invalidateQueries({ queryKey: ["shop-products"] });
      toast.success("Product removed");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const saveDelivery = useMutation({
    mutationFn: () => apiPut("/admin/shop/delivery", { delivery_gbp: Number(delivery) }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["pricing"] });
      setDelivery("");
      toast.success("Delivery fee updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="grid gap-4">
      <Panel testId="admin-shop-products">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-forest">Products</h2>
          <Button size="sm" className="ml-auto" onClick={() => setEditing("new")} data-testid="admin-product-add-button">
            <Plus className="size-4" /> Add product
          </Button>
        </div>
        <ul className="grid gap-2">
          {products?.map((p) => (
            <li key={p.id} className="flex items-center gap-3 rounded-xl border border-tan p-2" data-testid={`admin-product-${p.id}`}>
              <ProductImage fileId={p.image_file_id} alt={p.name} compact className="size-12 rounded-lg" />
              <button className="min-w-0 flex-1 text-left" onClick={() => setEditing(p)} data-testid={`admin-product-edit-${p.id}`}>
                <div className="truncate font-medium text-forest">{p.name}{!p.active && <span className="ml-2 text-xs text-sage">(hidden)</span>}</div>
                <div className="text-xs text-sage">{gbp(p.price_gbp)} · {p.stock} in stock{Object.keys(p.sizes).length ? ` · sizes ${Object.entries(p.sizes).map(([z, n]) => `${z} ${n}`).join(", ")}` : ""}{p.members_only ? " · members only" : ""}</div>
              </button>
              <Button size="icon-sm" variant="ghost" aria-label={`Remove ${p.name}`} onClick={() => remove.mutate(p.id)} data-testid={`admin-product-delete-${p.id}`}>
                <Trash2 className="size-4" />
              </Button>
            </li>
          ))}
        </ul>
        <div className="mt-4 flex flex-wrap items-end gap-2 border-t border-tan pt-3">
          <div className="grid gap-1.5">
            <Label htmlFor="delivery-fee">UK delivery fee (now {gbp(pricing?.delivery_gbp)})</Label>
            <Input id="delivery-fee" type="number" step="0.01" min={0} className="w-32" value={delivery} onChange={(e) => setDelivery(e.target.value)} data-testid="admin-delivery-input" />
          </div>
          <Button size="sm" variant="outline" disabled={delivery === "" || saveDelivery.isPending} onClick={() => saveDelivery.mutate()} data-testid="admin-delivery-save-button">Save fee</Button>
        </div>
      </Panel>
      <Panel testId="admin-shop-orders">
        <h2 className="mb-3 text-lg font-semibold text-forest">Orders</h2>
        {isError && <EmptyState>Orders couldn't load.</EmptyState>}
        {orders?.length === 0 && <EmptyState testId="admin-orders-empty">No orders yet.</EmptyState>}
        <ul className="grid gap-2">{orders?.map((o) => <OrderRow key={o.id} o={o} />)}</ul>
      </Panel>
      {editing && <ProductDialog key={editing === "new" ? "new" : editing.id} product={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
