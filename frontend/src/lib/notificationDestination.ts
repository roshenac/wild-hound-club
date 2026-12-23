import type { AppNotification } from "@/lib/types";

export function notificationDestination(notification: AppNotification, source: "bell" | "list" = "list") {
  if (notification.text.startsWith("Welcome to Wild Hound Club membership")) {
    return notification.link || "/skills";
  }
  if (notification.text.startsWith("Welcome to Wild Hound Club!")) return "/welcome";
  return source === "bell" ? "/notifications" : notification.link || "/notifications";
}
