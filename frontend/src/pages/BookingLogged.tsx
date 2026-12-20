import { Button } from "@/components/ui/button";
import { EmptyState, PageHeader, Panel, PhaseNote } from "@/components/ui-kit";
import { gbp, useConfig } from "@/lib/hooks";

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
