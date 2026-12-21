import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { CircleMarker, MapContainer, TileLayer, Tooltip, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { apiGet } from "@/lib/api";
import type { WaitlistMap as WaitlistMapData } from "@/lib/types";

function FitToAreas({ points }: { points: [number, number][] }) {
  const map = useMap();
  const key = points.map((p) => p.join(",")).join("|");
  useEffect(() => {
    if (points.length === 1) map.setView(points[0], 10);
    else if (points.length > 1) map.fitBounds(points, { padding: [30, 30], maxZoom: 11 });
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

/** Admin: where waiting-list people are, grouped by postcode district. Gold = enough people nearby to start a pack. */
export function WaitlistMap() {
  const { data, isLoading, isError } = useQuery({ queryKey: ["admin-waitlist-map"], queryFn: () => apiGet<WaitlistMapData>("/admin/waitlist/map") });
  if (isLoading) return <div className="mt-3 h-72 animate-pulse rounded-xl bg-cream" />;
  if (isError || !data) return <p className="mt-3 text-sm text-brick">The map couldn't load.</p>;
  const ready = data.areas.filter((a) => a.pack_ready);
  return (
    <div className="mt-3" data-testid="admin-waitlist-map">
      <div className="h-80 overflow-hidden rounded-xl border border-tan">
        <MapContainer center={[54.3, -2.5]} zoom={5} scrollWheelZoom={false} className="h-full w-full">
          <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
          <FitToAreas points={data.areas.map((a) => [a.lat, a.lng] as [number, number])} />
          {data.areas.map((a) => (
            <CircleMarker key={a.district} center={[a.lat, a.lng]} radius={7 + Math.min(14, a.count * 3)}
              pathOptions={{ color: a.pack_ready ? "#8A6418" : "#1D3525", fillColor: a.pack_ready ? "#C8962E" : "#5C7A5F", fillOpacity: 0.7, weight: 2 }}>
              <Tooltip>
                <b>{a.district}</b> · {a.count} on the list{a.nearby > a.count ? ` (${a.nearby} within ${data.radius_km} km)` : ""}
                <br />{a.names.join(", ")}
              </Tooltip>
            </CircleMarker>
          ))}
        </MapContainer>
      </div>
      <div className="mt-2 flex flex-wrap gap-4 text-xs text-sage">
        <span className="flex items-center gap-1.5"><span className="size-3 rounded-full bg-[#C8962E] ring-2 ring-[#8A6418]" /> {data.min_pack}+ people within {data.radius_km} km — could form a pack</span>
        <span className="flex items-center gap-1.5"><span className="size-3 rounded-full bg-[#5C7A5F] ring-2 ring-forest" /> On their own for now</span>
        {data.unplaced > 0 && <span data-testid="admin-waitlist-unplaced">{data.unplaced} without a recognised postcode</span>}
      </div>
      {ready.length > 0 && (
        <p className="mt-2 text-sm text-forest" data-testid="admin-waitlist-pack-areas">
          <b>Pack-ready areas:</b> {ready.map((a) => `${a.district} (${a.nearby})`).join(", ")}
        </p>
      )}
    </div>
  );
}
