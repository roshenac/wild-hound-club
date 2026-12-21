import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { Download } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { EmptyState, Panel } from "@/components/ui-kit";
import { apiBlob, apiGet } from "@/lib/api";
import type { CountRow, ReportSummary } from "@/lib/types";

const LABELS: Record<string, string> = {
  none: "No membership",
  active: "Active",
  past_due: "Payment overdue",
  cancelled: "Cancelled",
  expired: "Expired",
  requested: "Requested",
  processing: "Processing",
  dispatched: "Dispatched",
  fulfilled: "Fulfilled",
};

async function downloadCsv(kind: string) {
  try {
    const blob = await apiBlob(`/admin/reports/${kind}.csv`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `wild-hound-${kind}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  } catch {
    toast.error("The export couldn't be downloaded. Please try again.");
  }
}

function Stat({ label, value, testId }: { label: string; value: React.ReactNode; testId: string }) {
  return (
    <div>
      <div className="text-[11px] tracking-[0.08em] text-sage uppercase">{label}</div>
      <div className="font-serif-num text-2xl text-forest" data-testid={testId}>
        {value}
      </div>
    </div>
  );
}

function Breakdown({ rows, testId }: { rows: CountRow[]; testId: string }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  if (!rows.length) return <p className="mt-3 text-sm text-sage">Nothing yet.</p>;
  return (
    <ul className="mt-4 grid gap-2" data-testid={testId}>
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[8rem_1fr_2.5rem] items-center gap-2 text-sm">
          <span className="truncate text-forest">{LABELS[r.label] ?? r.label}</span>
          <span className="h-2 rounded-full bg-cream">
            <span className="block h-2 rounded-full bg-forest transition-[width] duration-500" style={{ width: `${(r.count / max) * 100}%` }} />
          </span>
          <span className="text-right font-medium text-forest">{r.count}</span>
        </li>
      ))}
    </ul>
  );
}

function ReportPanel({ title, kind, children, testId }: { title: string; kind?: string; children: React.ReactNode; testId: string }) {
  return (
    <Panel testId={testId}>
      <div className="mb-3 flex items-center gap-2">
        <h3 className="text-lg font-semibold text-forest">{title}</h3>
        {kind && (
          <Button size="sm" variant="outline" className="ml-auto" onClick={() => void downloadCsv(kind)} data-testid={`report-export-${kind}`}>
            <Download className="size-4" /> CSV
          </Button>
        )}
      </div>
      {children}
    </Panel>
  );
}

export function AdminInsights() {
  const { data: r, isError, isLoading } = useQuery({ queryKey: ["admin-report"], queryFn: () => apiGet<ReportSummary>("/admin/reports/summary") });
  if (isError) return <EmptyState testId="report-error">Reports couldn't load. Please try again.</EmptyState>;
  if (isLoading || !r) return <div className="h-64 animate-pulse rounded-[14px] bg-cream" />;
  return (
    <div className="grid gap-4">
      <p className="text-xs text-sage" data-testid="report-generated">Updated {format(new Date(r.generated_at), "dd/MM/yyyy HH:mm")}</p>
      <div className="grid gap-4 lg:grid-cols-2">
        <ReportPanel title="Members" kind="members" testId="report-members">
          <div className="grid grid-cols-3 gap-3">
            <Stat label="Total" value={r.members.total} testId="report-members-total" />
            <Stat label="New (30 days)" value={r.members.new_30d} testId="report-members-new" />
            <Stat label="Pending deletion" value={r.members.pending_deletion} testId="report-members-pending-deletion" />
          </div>
          <Breakdown rows={r.members.by_status} testId="report-members-breakdown" />
        </ReportPanel>
        <ReportPanel title="Payments" testId="report-payments">
          <div className="grid grid-cols-3 gap-3">
            <Stat label="Active members" value={r.payments.active_subscriptions} testId="report-payments-active" />
            <Stat label="Revenue (30 days)" value={`£${r.payments.revenue_30d_gbp.toFixed(2)}`} testId="report-payments-30d" />
            <Stat label="Revenue (all time)" value={`£${r.payments.revenue_total_gbp.toFixed(2)}`} testId="report-payments-total" />
          </div>
          <Breakdown rows={r.payments.by_kind} testId="report-payments-breakdown" />
          <p className="mt-3 rounded-lg bg-cream px-3 py-2 text-sm text-forest" data-testid="report-payments-note">{r.payments.note}</p>
        </ReportPanel>
        <ReportPanel title="Training progress" kind="progress" testId="report-progress">
          <div className="grid grid-cols-3 gap-3">
            <Stat label="Dogs" value={r.progress.dogs} testId="report-progress-dogs" />
            <Stat label="Levels done" value={r.progress.levels_completed} testId="report-progress-levels" />
            <Stat label="Skills passed" value={r.progress.skills_passed} testId="report-progress-passed" />
            <Stat label="Logs (30 days)" value={r.progress.logs_30d} testId="report-progress-logs" />
            <Stat label="Minutes (30 days)" value={r.progress.minutes_30d} testId="report-progress-minutes" />
            <Stat label="Awaiting approval" value={r.progress.pending_approvals} testId="report-progress-pending" />
          </div>
          <h4 className="mt-4 text-xs tracking-[0.08em] text-sage uppercase">Most completed skills</h4>
          <Breakdown rows={r.progress.top_skills} testId="report-progress-top-skills" />
        </ReportPanel>
        <ReportPanel title="Reward claims" kind="claims" testId="report-claims">
          <div className="grid grid-cols-3 gap-3">
            <Stat label="Total" value={r.claims.total} testId="report-claims-total" />
            <Stat label="Open" value={r.claims.open} testId="report-claims-open" />
          </div>
          <Breakdown rows={r.claims.by_status} testId="report-claims-breakdown" />
        </ReportPanel>
      </div>
    </div>
  );
}
