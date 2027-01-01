import { accountError } from "@/components/DataDownload";
import { MemberControls, accessLabel } from "@/components/MemberControls";
import { Button } from "@/components/ui/button";
import { useEffect, useState } from "react";
import { SignupAdmin } from "@/components/SignupAdmin";
import { StuckPayments } from "@/components/StuckPayments";
import { Link, Navigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { ArrowLeft, Search, Users } from "lucide-react";
import { toast } from "sonner";
import { BrandMark } from "@/components/BrandMark";
import { DogAvatar } from "@/components/DogAvatar";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmptyState, Panel } from "@/components/ui-kit";
import { AdminPods, AdminReports } from "@/pages/AdminPods";
import { AdminApprovals, AdminSkills, UnlockSkill } from "@/pages/AdminTraining";
import { AdminRewards } from "@/pages/AdminRewards";
import { AdminContent } from "@/pages/AdminContent";
import { AdminInsights } from "@/pages/AdminInsights";
import { AdminEvents } from "@/pages/AdminEvents";
import { AdminCommunity } from "@/pages/AdminCommunity";
import { AdminShop } from "@/pages/AdminShop";
import { apiGet, apiPatch, apiPut, errorMessage } from "@/lib/api";
import { dogAge, useConfig, useMe } from "@/lib/hooks";
import type { AppConfig, Dog, MemberRow, MembersResponse } from "@/lib/types";

function MemberDogs({ member, onClose }: { member: MemberRow | null; onClose: () => void }) {
  const { data: dogs } = useQuery({
    queryKey: ["admin-member-dogs", member?.user_id],
    queryFn: () => apiGet<Dog[]>(`/admin/members/${member!.user_id}/dogs`),
    enabled: !!member,
  });
  return (
    <Sheet open={!!member} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="overflow-y-auto" data-testid="admin-member-sheet">
        <SheetHeader>
          <SheetTitle className="font-heading text-forest">{member ? [member.first_name, member.last_name].filter(Boolean).join(" ") || member.email : ""}</SheetTitle>
          <SheetDescription>{member?.email}</SheetDescription>
        </SheetHeader>
        {member && <MemberControls key={member.user_id} member={member} onDeleted={onClose} />}
        <div className="grid gap-3 px-4">
          {dogs?.length === 0 && <EmptyState>No dogs registered.</EmptyState>}
          {dogs?.map((d) => (
            <div key={d.id} className="rounded-xl border border-tan p-3" data-testid={`admin-dog-${d.id}`}>
              <div className="flex items-center gap-3">
                <DogAvatar dog={d} className="size-11" />
                <div>
                  <div className="font-medium text-forest">{d.name}</div>
                  <div className="text-xs text-sage">
                    {d.breed || "Breed not set"} · {dogAge(d.date_of_birth)}
                  </div>
                </div>
              </div>
              <UnlockSkill dogId={d.id} />
            </div>
          ))}
        </div>
      </SheetContent>
    </Sheet>
  );
}

function ShopVisibility({ cfg }: { cfg: AppConfig | undefined }) {
  const qc = useQueryClient();
  const update = useMutation({
    mutationFn: (visible: boolean) => apiPut<AppConfig>("/admin/config/shop-visibility", { visible }),
    onSuccess: (next) => {
      qc.setQueryData(["config"], next);
      toast.success(next.shop_visible ? "Shop is now visible to members" : "Shop is hidden from members");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const visible = cfg?.shop_visible ?? false;
  return (
    <Panel className="flex flex-wrap items-center gap-3" testId="admin-shop-visibility">
      <div className="min-w-0 flex-1">
        <h2 className="text-lg font-semibold text-forest">Member shop</h2>
        <p className="mt-1 text-sm text-sage">{visible ? "Members can see the Shop tab." : "The Shop tab is hidden from members."}</p>
      </div>
      <Button variant={visible ? "outline" : "default"} disabled={update.isPending || !cfg} onClick={() => update.mutate(!visible)} data-testid="admin-shop-visibility-toggle">
        {update.isPending ? "Saving…" : visible ? "Hide shop" : "Show shop"}
      </Button>
    </Panel>
  );
}

function AdventuresVisibility({ cfg }: { cfg: AppConfig | undefined }) {
  const qc = useQueryClient();
  const update = useMutation({
    mutationFn: (visible: boolean) => apiPut<AppConfig>("/admin/config/adventures-visibility", { visible }),
    onSuccess: (next) => {
      qc.setQueryData(["config"], next);
      toast.success(next.adventures_visible ? "Adventures are now visible to members" : "Adventures are hidden from members");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const visible = cfg?.adventures_visible ?? false;
  return (
    <Panel className="flex flex-wrap items-center gap-3" testId="admin-adventures-visibility">
      <div className="min-w-0 flex-1">
        <h2 className="text-lg font-semibold text-forest">Adventures</h2>
        <p className="mt-1 text-sm text-sage">{visible ? "Members can see the Adventures tab." : "The Adventures tab is hidden from members."}</p>
      </div>
      <Button variant={visible ? "outline" : "default"} disabled={update.isPending || !cfg} onClick={() => update.mutate(!visible)} data-testid="admin-adventures-visibility-toggle">
        {update.isPending ? "Saving…" : visible ? "Hide adventures" : "Show adventures"}
      </Button>
    </Panel>
  );
}

function RewardsVisibility({ cfg }: { cfg: AppConfig | undefined }) {
  const qc = useQueryClient();
  const update = useMutation({
    mutationFn: (visible: boolean) => apiPut<AppConfig>("/admin/config/rewards-visibility", { visible }),
    onSuccess: (next) => {
      qc.setQueryData(["config"], next);
      toast.success(next.rewards_visible ? "Points & Rewards are now visible to members" : "Points & Rewards are hidden from members");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const visible = cfg?.rewards_visible ?? false;
  return (
    <Panel className="flex flex-wrap items-center gap-3" testId="admin-rewards-visibility">
      <div className="min-w-0 flex-1">
        <h2 className="text-lg font-semibold text-forest">Points &amp; Rewards</h2>
        <p className="mt-1 text-sm text-sage">{visible ? "Members can see their points and rewards." : "Points and rewards are hidden from members. Adventure Passports stay available."}</p>
      </div>
      <Button variant={visible ? "outline" : "default"} disabled={update.isPending || !cfg} onClick={() => update.mutate(!visible)} data-testid="admin-rewards-visibility-toggle">
        {update.isPending ? "Saving…" : visible ? "Hide points & rewards" : "Show points & rewards"}
      </Button>
    </Panel>
  );
}

function AdBannerSettings({ cfg }: { cfg: AppConfig | undefined }) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState({ enabled: false, label: "advertisement" as AppConfig["ad_banner_label"], title: "", text: "", url: "" });
  useEffect(() => {
    if (cfg) setDraft({ enabled: cfg.ad_banner_enabled, label: cfg.ad_banner_label, title: cfg.ad_banner_title, text: cfg.ad_banner_text, url: cfg.ad_banner_url });
  }, [cfg]);
  const update = useMutation({
    mutationFn: () => apiPut<AppConfig>("/admin/config/ad-banner", draft),
    onSuccess: (next) => {
      qc.setQueryData(["config"], next);
      toast.success(next.ad_banner_enabled ? "Advert banner published" : "Advert banner saved and hidden");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Panel testId="admin-ad-banner-settings">
      <form className="grid gap-3" onSubmit={(event) => { event.preventDefault(); update.mutate(); }}>
        <div>
          <h2 className="text-lg font-semibold text-forest">Featured business banner</h2>
          <p className="mt-1 text-sm text-sage">Feature a business for members. Choose an advertisement or an independent recommendation, and keep the banner hidden until enabled.</p>
        </div>
        <label className="flex items-center gap-2 text-sm font-medium text-forest">
          <input type="checkbox" checked={draft.enabled} onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })} /> Show banner
        </label>
        <div className="grid gap-1.5">
          <label className="text-sm font-medium text-forest">Disclosure</label>
          <Select value={draft.label} onValueChange={(value: string) => setDraft({ ...draft, label: value as AppConfig["ad_banner_label"] })}>
            <SelectTrigger aria-label="Banner disclosure" data-testid="admin-ad-banner-label">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="advertisement">Advertisement</SelectItem>
              <SelectItem value="recommendation">Independent recommendation</SelectItem>
            </SelectContent>
          </Select>
          <p className="text-xs text-sage">Choose the accurate label. Use independent recommendation when it is unpaid and unaffiliated.</p>
        </div>
        <Input aria-label="Featured business title" placeholder="Business or offer name" maxLength={100} value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} />
        <Textarea aria-label="Featured business description" placeholder="A short recommendation or advert" maxLength={240} value={draft.text} onChange={(event) => setDraft({ ...draft, text: event.target.value })} />
        <Input aria-label="Featured business destination URL" placeholder="https://business.example/offer" maxLength={500} value={draft.url} onChange={(event) => setDraft({ ...draft, url: event.target.value })} />
        <Button type="submit" className="w-fit" disabled={!cfg || update.isPending}>{update.isPending ? "Saving…" : "Save banner"}</Button>
      </form>
    </Panel>
  );
}

export default function Admin() {
  const { data: me, isLoading: meLoading } = useMe();
  const { data: cfg } = useConfig();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [viewing, setViewing] = useState<MemberRow | null>(null);
  const isAdmin = me?.role === "admin";
  const { data, isError } = useQuery({
    queryKey: ["admin-members"],
    queryFn: () => apiGet<MembersResponse>("/admin/members"),
    enabled: isAdmin,
  });

  const setRole = useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) => apiPatch(`/admin/members/${id}/role`, { role }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["admin-members"] });
      toast.success("Role updated");
    },
    onError: accountError,
  });

  if (!meLoading && me && !isAdmin) return <Navigate to="/" replace />;

  const rows = (data?.members ?? []).filter((m) =>
    `${m.first_name} ${m.last_name} ${m.email} ${m.instagram_handle}`.toLowerCase().includes(q.toLowerCase()),
  );
  const active = data?.members.filter((m) => m.membership_status === "active").length ?? 0;

  return (
    <div className="min-h-dvh bg-canvas">
      <header className="border-b border-tan bg-forest text-cream">
        <div className="mx-auto flex h-14 max-w-[1120px] items-center gap-2 px-3 sm:h-16 sm:gap-3 sm:px-4 md:px-6">
          <BrandMark className="bg-cream text-forest" />
          <span className="min-w-0 truncate font-heading text-base sm:text-lg">Wild Hound Club · Admin</span>
          <Link to="/" className="ml-auto inline-flex shrink-0 items-center gap-1 text-xs text-cream/80 hover:text-cream sm:gap-1.5 sm:text-sm" data-testid="admin-back-to-app-link">
            <ArrowLeft className="size-4" /> Back to app
          </Link>
        </div>
      </header>
      <main className="mx-auto grid max-w-[1120px] grid-cols-[minmax(0,1fr)] gap-4 px-3 py-4 sm:gap-5 sm:px-4 sm:py-5 md:px-6 md:py-6">
        <div className="grid gap-3 sm:grid-cols-3">
          <Panel>
            <div className="text-[11px] tracking-[0.08em] text-sage uppercase">Registered members</div>
            <div className="font-serif-num text-3xl text-forest" data-testid="admin-stat-members">
              {data?.members.length ?? "—"}
            </div>
          </Panel>
          <Panel>
            <div className="text-[11px] tracking-[0.08em] text-sage uppercase">Active subscriptions</div>
            <div className="font-serif-num text-3xl text-forest" data-testid="admin-stat-active">
              {data ? active : "—"}
            </div>
          </Panel>
          <Panel>
            <div className="text-[11px] tracking-[0.08em] text-sage uppercase">Dogs registered</div>
            <div className="font-serif-num text-3xl text-forest" data-testid="admin-stat-dogs">
              {data?.members.reduce((n, m) => n + m.dog_count, 0) ?? "—"}
            </div>
          </Panel>
        </div>

        <StuckPayments />
        <ShopVisibility cfg={cfg} />
        <AdventuresVisibility cfg={cfg} />
        <RewardsVisibility cfg={cfg} />
        <AdBannerSettings cfg={cfg} />
        <Tabs defaultValue="members" className="min-w-0">
          <div className="-mx-3 overflow-x-auto px-3 pb-1 [scrollbar-width:none] sm:-mx-4 sm:px-4 lg:mx-0 lg:px-0">
          <TabsList className="h-auto w-max flex-nowrap lg:w-auto lg:flex-wrap" data-testid="admin-tabs">
            <TabsTrigger value="members" data-testid="admin-tab-members">Members</TabsTrigger>
            <TabsTrigger value="pods" data-testid="admin-tab-pods">Training Pods</TabsTrigger>
            <TabsTrigger value="insights" data-testid="admin-tab-insights">Reports</TabsTrigger>
            <TabsTrigger value="reports" data-testid="admin-tab-reports">Moderation</TabsTrigger>
            <TabsTrigger value="approvals" data-testid="admin-tab-approvals">Approvals</TabsTrigger>
            <TabsTrigger value="training" data-testid="admin-tab-training">Training</TabsTrigger>
            <TabsTrigger value="rewards" data-testid="admin-tab-rewards">Rewards</TabsTrigger>
            <TabsTrigger value="events" data-testid="admin-tab-events">Events</TabsTrigger>
            <TabsTrigger value="community" data-testid="admin-tab-community">Packs &amp; adventures</TabsTrigger>
            <TabsTrigger value="shop" data-testid="admin-tab-shop">Shop</TabsTrigger>
            <TabsTrigger value="content" data-testid="admin-tab-content">Content &amp; files</TabsTrigger>
          </TabsList>
          </div>
          <TabsContent value="pods" className="mt-4"><AdminPods /></TabsContent>
          <TabsContent value="insights" className="mt-4"><AdminInsights /></TabsContent>
          <TabsContent value="content" className="mt-4"><AdminContent /></TabsContent>
          <TabsContent value="events" className="mt-4"><AdminEvents /></TabsContent>
          <TabsContent value="community" className="mt-4"><AdminCommunity /></TabsContent>
          <TabsContent value="shop" className="mt-4"><AdminShop /></TabsContent>
          <TabsContent value="reports" className="mt-4"><AdminReports /></TabsContent>
          <TabsContent value="approvals" className="mt-4"><AdminApprovals /></TabsContent>
          <TabsContent value="rewards" className="mt-4"><AdminRewards /></TabsContent>
          <TabsContent value="training" className="mt-4"><AdminSkills /></TabsContent>
          <TabsContent value="members" className="mt-4">
            <div className="mb-4"><SignupAdmin /></div>
        <Panel testId="admin-members-panel">
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <h2 className="flex items-center gap-2 text-lg font-semibold text-forest">
              <Users className="size-5" /> Members
            </h2>
            <div className="relative ml-auto w-full sm:w-64">
              <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-sage" />
              <Input className="pl-8" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} data-testid="admin-members-search" />
            </div>
          </div>
          {isError && <EmptyState>Members couldn't load.</EmptyState>}
          <Table>
            <TableHeader>
              <TableRow className="bg-cream/60">
                <TableHead>Member</TableHead>
                <TableHead>Instagram</TableHead>
                <TableHead>Joined</TableHead>
                <TableHead>Current membership status</TableHead>
                <TableHead>Dogs</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Access</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((m) => (
                <TableRow key={m.user_id} data-testid={`admin-member-row-${m.user_id}`}>
                  <TableCell>
                    <button className="text-left hover:underline" onClick={() => setViewing(m)} data-testid={`admin-member-open-${m.user_id}`}>
                      <div className="font-medium text-forest">{[m.first_name, m.last_name].filter(Boolean).join(" ") || "—"}</div>
                      <div className="text-xs text-sage">{m.email}</div>
                    </button>
                  </TableCell>
                  <TableCell>
                    {m.instagram_handle ? <a className="text-sm text-forest underline" href={`https://www.instagram.com/${encodeURIComponent(m.instagram_handle)}/`} target="_blank" rel="noreferrer" data-testid={`admin-member-instagram-${m.user_id}`}>@{m.instagram_handle}</a> : <span className="text-sm text-sage">—</span>}
                  </TableCell>
                  <TableCell className="text-sm text-sage">{m.created_at ? format(new Date(m.created_at), "dd/MM/yyyy") : "—"}</TableCell>
                  <TableCell>
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${m.membership_status === "active" ? "bg-forest/10 text-forest" : m.membership_status === "past_due" ? "bg-honey-soft text-honey" : m.membership_status === "cancelled" || m.membership_status === "expired" ? "bg-brick-soft text-brick" : "bg-cream text-sage"}`} data-testid={`admin-membership-status-${m.user_id}`}>
                      {{ active: "Active", past_due: "Payment overdue", cancelled: "Cancelled", expired: "Expired", none: "None" }[m.membership_status]}
                    </span>
                    {m.deletion_scheduled_for && (
                      <span className="ml-1.5 rounded-full bg-destructive/10 px-2.5 py-0.5 text-xs font-semibold text-destructive" data-testid={`admin-member-deletion-${m.user_id}`}>
                        Deleting {format(new Date(m.deletion_scheduled_for), "dd/MM")}
                      </span>
                    )}
                  </TableCell>
                  <TableCell>{m.dog_count}</TableCell>
                  <TableCell>
                    <Select disabled={m.access_state !== "active" || !!m.deletion_scheduled_for || setRole.isPending} value={m.role} onValueChange={(v: string) => {
                      if (v !== m.role && window.confirm(`Change ${m.email} to ${v}? This will sign them out of Wild Hound on all devices.`))
                        setRole.mutate({ id: m.user_id, role: v });
                    }}>
                      <SelectTrigger size="sm" className="w-28" data-testid={`admin-member-role-${m.user_id}`}>
                        <SelectValue>{(v) => (v === "admin" ? "Admin" : "Member")}</SelectValue>
                      </SelectTrigger>
                      <SelectContent>
                        {data?.roles.map((r) => (
                          <SelectItem key={r} value={r}>
                            {r === "admin" ? "Admin" : "Member"}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <span className={m.access_state === "active" ? "text-sage" : "font-semibold text-brick"}>{accessLabel[m.access_state]}</span>
                      <Button size="sm" variant="outline" onClick={() => setViewing(m)} aria-label={`Manage ${m.email}`}>Manage</Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Panel>
          </TabsContent>
        </Tabs>
        <p className="text-xs text-sage italic">Refunds and subscription changes are made in your Stripe Dashboard.</p>
      </main>
      <MemberDogs member={data?.members.find((m) => m.user_id === viewing?.user_id) ?? null} onClose={() => setViewing(null)} />
    </div>
  );
}
