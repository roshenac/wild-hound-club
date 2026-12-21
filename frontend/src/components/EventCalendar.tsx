import { useState } from "react";
import { addMonths, eachDayOfInterval, endOfMonth, endOfWeek, format, isSameDay, isSameMonth, isToday, startOfMonth, startOfWeek } from "date-fns";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { WhcEvent } from "@/lib/types";
import { cn } from "@/lib/utils";

const DOT: Record<string, string> = { walk: "bg-forest", assessment: "bg-[#C8962E]" };

/** Month grid of every upcoming walk and assessment. Days with your bookings are ringed; pick a day to see its events. */
export function EventCalendar({ events, bookedIds, renderDay }: {
  events: WhcEvent[]; bookedIds: Set<string>; renderDay: (evs: WhcEvent[]) => React.ReactNode;
}) {
  const first = events.length ? new Date(events.map((e) => e.start_at).sort()[0]) : new Date();
  const [month, setMonth] = useState(startOfMonth(first < new Date() ? new Date() : first));
  const [day, setDay] = useState<Date | null>(null);
  const days = eachDayOfInterval({ start: startOfWeek(startOfMonth(month), { weekStartsOn: 1 }), end: endOfWeek(endOfMonth(month), { weekStartsOn: 1 }) });
  const on = (d: Date) => events.filter((e) => isSameDay(new Date(e.start_at), d));
  const picked = day ? on(day) : [];
  const inMonth = events.filter((e) => isSameMonth(new Date(e.start_at), month)).length;
  return (
    <div data-testid="event-calendar">
      <div className="mb-2 flex items-center gap-2">
        <Button size="icon-sm" variant="outline" aria-label="Previous month" onClick={() => { setMonth(addMonths(month, -1)); setDay(null); }} data-testid="calendar-prev">
          <ChevronLeft className="size-4" />
        </Button>
        <h3 className="min-w-36 text-center font-heading text-lg text-forest" data-testid="calendar-month">{format(month, "MMMM yyyy")}</h3>
        <Button size="icon-sm" variant="outline" aria-label="Next month" onClick={() => { setMonth(addMonths(month, 1)); setDay(null); }} data-testid="calendar-next">
          <ChevronRight className="size-4" />
        </Button>
        <span className="ml-auto text-xs text-sage" data-testid="calendar-month-count">{inMonth} event{inMonth === 1 ? "" : "s"} this month</span>
      </div>
      <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold tracking-wide text-sage uppercase">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="py-1">{d}</div>)}
      </div>
      <div className="grid grid-cols-7 gap-1">
        {days.map((d) => {
          const evs = on(d);
          const mine = evs.some((e) => bookedIds.has(e.id));
          const sel = day && isSameDay(d, day);
          return (
            <button key={d.toISOString()} type="button" disabled={!evs.length} onClick={() => setDay(sel ? null : d)}
              className={cn("flex min-h-16 flex-col items-start rounded-lg border p-1.5 text-left transition-[background-color,border-color,transform] duration-150 sm:min-h-20",
                isSameMonth(d, month) ? "bg-white" : "bg-cream/40 text-sage/50",
                evs.length ? "cursor-pointer border-tan hover:-translate-y-0.5 hover:border-forest/50" : "cursor-default border-transparent",
                sel && "border-forest bg-moss-soft/50", mine && "ring-2 ring-[#2E7D32]/60")}
              data-testid={`calendar-day-${format(d, "yyyy-MM-dd")}`} aria-label={`${format(d, "EEEE d MMMM")}: ${evs.length} event${evs.length === 1 ? "" : "s"}`}>
              <span className={cn("text-xs font-semibold", isToday(d) && "rounded-full bg-forest px-1.5 text-cream")}>{format(d, "d")}</span>
              <span className="mt-auto flex w-full flex-col gap-0.5">
                {evs.slice(0, 2).map((e) => (
                  <span key={e.id} className="flex items-center gap-1 truncate text-[10px] leading-tight text-forest">
                    <span className={cn("size-1.5 shrink-0 rounded-full", DOT[e.kind])} />
                    <span className="hidden truncate sm:inline">{e.title}</span>
                  </span>
                ))}
                {evs.length > 2 && <span className="text-[10px] text-sage">+{evs.length - 2}</span>}
              </span>
            </button>
          );
        })}
      </div>
      <div className="mt-2 flex flex-wrap gap-4 text-xs text-sage">
        <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-forest" /> Hill walk</span>
        <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-[#C8962E]" /> Assessment day</span>
        <span className="flex items-center gap-1.5"><span className="size-3 rounded ring-2 ring-[#2E7D32]/60" /> You're booked</span>
      </div>
      {day && (
        <div className="mt-4" data-testid="calendar-day-events">
          <h4 className="mb-2 font-semibold text-forest">{format(day, "EEEE d MMMM")}</h4>
          {renderDay(picked)}
        </div>
      )}
    </div>
  );
}
