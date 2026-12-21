import { cn } from "@/lib/utils";

export const LOGO_SRC = "/api/brand/logo-192.png";

export function BrandMark({ className }: { className?: string }) {
  return (
    <img
      src={LOGO_SRC}
      alt=""
      aria-hidden
      width={40}
      height={40}
      className={cn("size-10 shrink-0 rounded-lg bg-forest object-cover shadow-sm", className)}
      data-testid="brand-logo"
    />
  );
}
