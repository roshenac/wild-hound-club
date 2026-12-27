import { Link } from "react-router-dom";
import { Panel } from "@/components/ui-kit";

export function MembershipRequired({ feature }: { feature: string }) {
  return (
    <Panel title={`${feature} requires an active membership`} testId="membership-required">
      <p className="text-sm text-sage">
        Your membership is not active, so you can’t access Training Pods or Find Your Pack. Your unlocked skills remain available.
      </p>
      <Link to="/account" className="mt-3 inline-flex text-sm font-semibold text-forest underline underline-offset-2" data-testid="membership-required-account-link">
        View membership
      </Link>
    </Panel>
  );
}
