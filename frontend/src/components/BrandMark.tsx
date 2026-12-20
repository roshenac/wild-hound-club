import { cn } from "@/lib/utils";

// Placeholder mark until the club's own logo file is supplied.
export function BrandMark({ className }: { className?: string }) {
  return (
    <span
      className={cn("inline-flex size-9 items-center justify-center rounded-md bg-forest text-cream shadow-sm", className)}
      aria-hidden
    >
      <svg viewBox="0 0 32 32" className="size-6" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">
        <path d="M3 25 L12 11 L17 18 L21 13 L29 25 Z" />
        <path d="M10 14.2 L12 11 L14.2 14.4" />
        <circle cx="23.5" cy="7.5" r="2" />
      </svg>
    </span>
  );
}
