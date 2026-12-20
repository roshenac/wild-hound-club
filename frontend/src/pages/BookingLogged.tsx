import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { Button } from "@/components/ui/button";
import { EmptyState, PageHeader, Panel, PhaseNote } from "@/components/ui-kit";
import { apiGet } from "@/lib/api";
import { gbp, useConfig } from "@/lib/hooks";
import type { TrainingLog } from "@/lib/types";

export function Booking() {
  const { data: cfg } = useConfig();
  return (
    <div>
      <PageHeader
        title="Assessments & Monthly Walks"
        intro={
          <p data-testid="booking-pricing-line">
            <b className="text-forest">Pricing:</b> Monthly hill walk {gbp(cfg?.walk_price_gbp)} per dog (includes free unlock access to that walk’s
            related skill). Assessment day {gbp(cfg?.assessment_price_gbp)}. Member bookings are logged automatically.
          </p>
        }
      />
      <Panel title="Booking Overview" testId="booking-overview">
        <p className="text-sm text-sage">See your upcoming bookings, available events, and past/completed events in one place.</p>
        <Button variant="outline" size="sm" className="mt-3" disabled data-testid="booking-filters-button">
          Filters
        </Button>
      </Panel>
      <Panel className="mt-5" title="Your Upcoming Bookings" testId="booking-upcoming">
        <EmptyState>You are not booked into any upcoming events yet.</EmptyState>
      </Panel>
      <Panel className="mt-5" title="Available to Book" testId="booking-available">
        <EmptyState>No upcoming events available for booking yet.</EmptyState>
      </Panel>
      <Panel className="mt-5" title="Past & Completed" testId="booking-past">
        <EmptyState>Your past walks and assessments will appear here.</EmptyState>
      </Panel>
      <PhaseNote>Hill-walk and assessment booking opens in Phase 5.</PhaseNote>
    </div>
  );
}

export function Logged() {
  const { data: logs, isError } = useQuery({ queryKey: ["training-logs"], queryFn: () => apiGet<TrainingLog[]>("/training-logs") });
  return (
    <div>
      <PageHeader title="Logged Skills" intro="Review all saved practice logs by skill." />
      <Panel testId="logged-panel">
        <div className="text-sm text-forest" data-testid="logged-total">
          Total Logged Sessions: <b>{logs?.length ?? 0}</b>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="outline" size="sm" disabled data-testid="logged-group-button">
            Group by Skill
          </Button>
          <Button variant="outline" size="sm" disabled data-testid="logged-select-multiple-button">
            Select Multiple
          </Button>
        </div>
        <div className="mt-4">
          {isError && <EmptyState>Logs couldn't load right now.</EmptyState>}
          {!isError && (logs ?? []).length === 0 && (
            <EmptyState testId="logged-empty">No sessions logged yet. Join a Training Pod to start logging sessions.</EmptyState>
          )}
          <ul className="grid gap-2" data-testid="logged-list">
            {logs?.map((l) => (
              <li key={l.id} className="rounded-xl border border-tan p-3 text-sm" data-testid={`logged-item-${l.id}`}>
                <div className="flex flex-wrap justify-between gap-2">
                  <span className="font-medium text-forest">{l.dog_name}{l.pod_id && <span className="ml-2 rounded-full bg-cream px-2 py-0.5 text-[11px]">Pod session</span>}</span>
                  <span className="text-xs text-sage">
                    {format(new Date(l.date), "dd/MM/yyyy")} · {l.duration_min} min
                  </span>
                </div>
                {l.notes && <p className="mt-1 text-sage">{l.notes}</p>}
              </li>
            ))}
          </ul>
        </div>
      </Panel>
      <PhaseNote>Skill-by-skill logging, filters, editing and multi-select arrive with training levels.</PhaseNote>
    </div>
  );
}
