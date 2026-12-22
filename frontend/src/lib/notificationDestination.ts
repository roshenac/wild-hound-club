import type { AppNotification } from "@/lib/types";

export function isWelcomeNotification(notification: AppNotification) {
  return notification.text.startsWith("Welcome to Wild Hound Club!") ||
    notification.text.startsWith("Welcome to Wild Hound Club membership —");
}

export function notificationDestination(notification: AppNotification) {
  return isWelcomeNotification(notification) ? "/welcome" : notification.link || "/notifications";
}
