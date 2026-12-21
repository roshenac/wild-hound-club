import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ChevronDown, CloudSun, Droplets, Wind } from "lucide-react";
import { apiGet } from "@/lib/api";
import type { Weather } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Walk-day forecast (about 2 weeks ahead) with a "what to pack" list. */
export function WeatherChip({ at, place, lat, lng, testId }: { at: string; place: string; lat?: number | null; lng?: number | null; testId: string }) {
  const [open, setOpen] = useState(false);
  const params = new URLSearchParams({ at, place });
  if (lat != null && lng != null) {
    params.set("lat", String(lat));
    params.set("lng", String(lng));
  }
  const { data, isLoading } = useQuery({
    queryKey: ["weather", params.toString()],
    queryFn: () => apiGet<Weather>(`/weather?${params}`),
    staleTime: 30 * 60_000,
    retry: false,
  });
  if (isLoading) return <div className="mt-2 h-7 w-48 animate-pulse rounded-full bg-cream" />;
  if (!data) return null;
  if (!data.available)
    return (
      <p className="mt-2 flex items-center gap-1.5 text-xs text-sage" data-testid={testId}>
        <CloudSun className="size-3.5" /> {data.reason}
      </p>
    );
  return (
    <div className="mt-2 rounded-xl bg-cream/70 px-3 py-2 text-xs text-forest" data-testid={testId}>
      <button type="button" className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 text-left" onClick={() => setOpen(!open)} aria-expanded={open} data-testid={`${testId}-toggle`}>
        <span className="flex items-center gap-1 font-semibold"><CloudSun className="size-3.5" /> {data.summary} · {data.temp_c}°C</span>
        <span className="text-sage">feels {data.feels_c}°</span>
        <span className="flex items-center gap-1"><Droplets className="size-3.5" /> {data.rain_chance}%</span>
        <span className="flex items-center gap-1"><Wind className="size-3.5" /> {data.wind_kmh} km/h</span>
        <ChevronDown className={cn("ml-auto size-3.5 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="mt-2 border-t border-tan pt-2">
          <p className="font-semibold">What to pack</p>
          <ul className="mt-1 list-disc pl-4 text-sage">{data.tips.map((t) => <li key={t}>{t}</li>)}</ul>
          <Link to="/explore/packing" className="mt-1.5 inline-block font-semibold text-forest underline-offset-2 hover:underline" data-testid={`${testId}-packing-link`}>Open the full packing list →</Link>
          <p className="mt-1 text-[11px] text-sage">Forecast for {data.place}</p>
        </div>
      )}
    </div>
  );
}
