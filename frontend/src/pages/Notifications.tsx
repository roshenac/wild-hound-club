import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import { Bell, ChevronLeft } from "lucide-react";
import { apiGet } from "@/lib/api";
import type { AppNotification } from "@/lib/types";
import { PageHeader, Panel } from "@/components/ui-kit";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { notificationDestination } from "@/lib/notificationDestination";

export default function Notifications() {
  const navigate = useNavigate();
  const { data = [], isLoading, isError } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiGet<AppNotification[]>("/notifications"),
    refetchInterval: 60_000,
  });

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Button variant="ghost" size="sm" onClick={() => navigate(-1)} data-testid="notifications-back">
        <ChevronLeft className="size-4" /> Back
      </Button>
      <PageHeader title="Notifications" intro="All the updates you’ve received." />
      <Panel>
        {isLoading ? (
          <p className="py-8 text-center text-sm text-sage">Loading notifications…</p>
        ) : isError ? (
          <p className="py-8 text-center text-sm text-brick">Notifications couldn’t be loaded. Please try again.</p>
        ) : data.length === 0 ? (
          <div className="py-10 text-center">
            <Bell className="mx-auto size-7 text-sage" />
            <p className="mt-2 text-sm text-sage">You haven’t received any notifications yet.</p>
          </div>
        ) : (
          <ul className="divide-y divide-tan" data-testid="notifications-list">
            {data.map((notification) => (
              <li key={notification.id}>
                <button
                  type="button"
                  className={cn("w-full px-4 py-4 text-left transition-colors hover:bg-canvas sm:px-5", !notification.read && "bg-cream/40")}
                  onClick={() => navigate(notificationDestination(notification))}
                  data-testid={`notification-${notification.id}`}
                >
                  <div className="flex items-start gap-3">
                    <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", notification.read ? "bg-transparent" : "bg-brick")} aria-hidden="true" />
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm text-forest">{notification.text}</span>
                      <span className="mt-1 block text-xs text-sage">{formatDistanceToNow(new Date(notification.created_at), { addSuffix: true })}</span>
                    </span>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
