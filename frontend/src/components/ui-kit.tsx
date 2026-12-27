import { useActiveDog, useConfig, useOverview } from "@/lib/hooks";
import { cn } from "@/lib/utils";

export function Chip({ children, className, testId }: { children: React.ReactNode; className?: string; testId?: string }) {
  return (
    <span
      data-testid={testId}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border border-[#CDBB8A] bg-white px-2.5 py-1 text-[11px] font-semibold text-forest sm:px-3 sm:text-xs",
        className,
      )}
    >
      {children}
    </span>
  );
}

export function PageHeader({ title, intro, action }: { title: string; intro?: React.ReactNode; action?: React.ReactNode }) {
  const { activeDog } = useActiveDog();
  const { data: cfg } = useConfig();
  const { data, isError } = useOverview(activeDog?.id);
  const ov = isError ? undefined : data;
  return (
    <header className="mb-4 animate-rise sm:mb-6">
      <h1 className="text-2xl font-semibold tracking-tight text-forest sm:text-3xl md:text-4xl" data-testid="page-title">
        {title}
      </h1>
      <div className="mt-2 flex flex-wrap items-center gap-1.5 sm:mt-3 sm:gap-2">
        {cfg?.rewards_visible && <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
          <Chip testId="header-rank-chip">
            Rank: <span className="text-sage">○</span> {ov?.rank.title ?? "No Rank Yet"}
          </Chip>
          <Chip testId="header-points-chip">Points: {ov?.points ?? 0}</Chip>
        </div>}
        {action && <div className="ml-auto">{action}</div>}
      </div>
      {intro && <div className="mt-3 max-w-2xl text-sm leading-relaxed text-sage sm:mt-4">{intro}</div>}
    </header>
  );
}

export function Panel({
  children,
  className,
  title,
  testId,
}: {
  children: React.ReactNode;
  className?: string;
  title?: string;
  testId?: string;
}) {
  return (
    <section data-testid={testId} className={cn("min-w-0 rounded-[14px] border border-tan bg-white p-3 sm:p-4 md:p-5", className)}>
      {title && <h2 className="mb-3 text-lg font-semibold text-forest">{title}</h2>}
      {children}
    </section>
  );
}

export function StatTile({ label, value, testId, action }: { label: string; value: React.ReactNode; testId?: string; action?: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-2 rounded-xl border border-tan bg-white px-3.5 py-3">
      <div className="min-w-0">
        <div className="text-[11px] font-medium uppercase tracking-[0.08em] text-sage">{label}</div>
        <div className="mt-1 truncate text-lg font-semibold text-forest" data-testid={testId}>
          {value}
        </div>
      </div>
      {action}
    </div>
  );
}

export function ProgressBar({ pct, testId }: { pct: number; testId?: string }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-cream" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} data-testid={testId}>
      <div className="h-full origin-left animate-grow rounded-full bg-forest" style={{ width: `${Math.max(pct, 0)}%` }} />
    </div>
  );
}

export function EmptyState({ children, testId }: { children: React.ReactNode; testId?: string }) {
  return (
    <div data-testid={testId} className="rounded-xl border border-dashed border-tan bg-canvas px-4 py-6 text-center text-sm text-sage">
      {children}
    </div>
  );
}

export function PhaseNote({ children }: { children: React.ReactNode }) {
  return <p className="mt-2 text-xs text-sage/90 italic">{children}</p>;
}
