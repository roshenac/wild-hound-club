import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import { Bell } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { apiGet, apiPost } from "@/lib/api";
import type { AppNotification } from "@/lib/types";
import { isWelcomeNotification } from "@/lib/notificationDestination";
import { cn } from "@/lib/utils";

export function NotificationBell() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { data } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiGet<AppNotification[]>("/notifications"),
    refetchInterval: 60_000,
  });
  const readAll = useMutation({
    mutationFn: () => apiPost<void>("/notifications/read-all"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const unread = data?.filter((n) => !n.read).length ?? 0;
  return (
    <Popover onOpenChange={(o) => !o && unread > 0 && readAll.mutate()}>
      <PopoverTrigger
        aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}
        data-testid="notifications-trigger"
        className="relative flex size-9 items-center justify-center rounded-full border border-tan bg-white text-forest transition-colors hover:bg-cream"
      >
        <Bell className="size-4" />
        {unread > 0 && (
          <span className="absolute -top-0.5 -right-0.5 flex size-4 items-center justify-center rounded-full bg-brick text-[10px] font-bold text-white" data-testid="notifications-unread-count">
            {unread}
          </span>
        )}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0" data-testid="notifications-panel">
        <div className="border-b border-tan px-4 py-2.5 font-heading text-forest">Notifications</div>
        <ul className="max-h-80 overflow-y-auto">
          {(data ?? []).length === 0 && <li className="px-4 py-6 text-center text-sm text-sage">You're all caught up.</li>}
          {data?.map((n) => (
            <li key={n.id}>
              <button
                type="button"
                className={cn("w-full px-4 py-3 text-left text-sm transition-colors hover:bg-canvas", !n.read && "bg-cream/40")}
                onClick={() => navigate(isWelcomeNotification(n) ? "/welcome" : "/notifications")}
                data-testid={`notification-${n.id}`}
              >
                <div className="text-forest">{n.text}</div>
                <div className="mt-0.5 text-xs text-sage">{formatDistanceToNow(new Date(n.created_at), { addSuffix: true })}</div>
              </button>
            </li>
          ))}
        </ul>
        <div className="border-t border-tan p-2">
          <button
            type="button"
            className="w-full rounded-md px-3 py-2 text-center text-sm font-semibold text-forest transition-colors hover:bg-canvas"
            onClick={() => navigate("/notifications")}
            data-testid="notifications-view-all"
          >
            View all
          </button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
