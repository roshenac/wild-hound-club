import { useEffect, useMemo, useRef } from "react";
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from "react-leaflet";
import { directionsUrl } from "@/lib/geo";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Adventure } from "@/lib/types";

const HEART = '<svg viewBox="0 0 24 24" width="55%" height="55%" style="transform:rotate(45deg)" fill="#fff"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>';
const makePin = (size: number, color: string, fav = false) => L.divIcon({
  className: "",
  html: `<div style="width:${size}px;height:${size}px;border-radius:50% 50% 50% 0;background:${color};transform:rotate(-45deg);border:3px solid #EFE8D3;box-shadow:0 4px 10px rgba(29,53,37,.35);transition:transform .2s;display:grid;place-items:center">${fav ? HEART : ""}</div>`,
  iconSize: [size, size],
  iconAnchor: [size / 2, size],
  popupAnchor: [0, -size + 2],
});
const pin = makePin(26, "#1D3525");
const activePin = makePin(34, "#9C2A2A");
const favPin = makePin(30, "#C2410C", true);
const favActivePin = makePin(36, "#9C2A2A", true);

function FlyTo({ target, markers }: { target: Adventure | undefined; markers: React.RefObject<Record<string, L.Marker | null>> }) {
  const map = useMap();
  useEffect(() => {
    if (!target || target.lat == null || target.lng == null) return;
    map.flyTo([target.lat, target.lng], Math.max(map.getZoom(), 13), { duration: 0.8 });
    const t = setTimeout(() => markers.current?.[target.id]?.openPopup(), 850);
    return () => clearTimeout(t);
  }, [map, target, markers]);
  return null;
}

function FitBounds({ points }: { points: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    if (points.length === 1) map.setView(points[0], 11);
    else if (points.length > 1) map.fitBounds(L.latLngBounds(points), { padding: [30, 30], maxZoom: 12 });
  }, [map, points]);
  return null;
}

/** OpenStreetMap with a pin for each adventure that has a location. */
export default function AdventureMap({ adventures, selectedId, onSelect, me }: { adventures: Adventure[]; selectedId: string | null; onSelect: (id: string) => void; me?: [number, number] | null }) {
  const pinned = adventures.filter((a) => a.lat != null && a.lng != null);
  const sig = pinned.map((a) => `${a.id}:${a.lat}:${a.lng}`).join("|");
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const points = useMemo(() => pinned.map((a) => [a.lat!, a.lng!] as [number, number]), [sig]);
  const markers = useRef<Record<string, L.Marker | null>>({});
  const target = pinned.find((a) => a.id === selectedId);
  return (
    <div className="relative z-0 mb-5 h-72 overflow-hidden rounded-[14px] border border-tan sm:h-96" data-testid="explore-map">
      <MapContainer center={[54.3, -2.5]} zoom={5} scrollWheelZoom={false} className="h-full w-full">
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <FitBounds points={points} />
        <FlyTo target={target} markers={markers} />
        {me && <CircleMarker center={me} radius={7} pathOptions={{ color: "#fff", weight: 3, fillColor: "#2563eb", fillOpacity: 1 }} />}
        {pinned.filter((a) => a.route?.length > 1).map((a) => (
          <Polyline key={`r-${a.id}-${a.id === selectedId}`} positions={a.route} eventHandlers={{ click: () => onSelect(a.id) }}
            pathOptions={a.id === selectedId ? { color: "#9C2A2A", weight: 5, opacity: 0.95 } : { color: "#1D3525", weight: 3, opacity: 0.6, dashArray: "6 6" }} />
        ))}
        {pinned.map((a) => (
          <Marker key={a.id} ref={(m) => { markers.current[a.id] = m; }} position={[a.lat!, a.lng!]} icon={a.id === selectedId ? (a.is_favourite ? favActivePin : activePin) : a.is_favourite ? favPin : pin}
            zIndexOffset={a.id === selectedId ? 1000 : 0} eventHandlers={{ click: () => onSelect(a.id) }}>
            <Popup>
              <b>{a.title}</b>
              {a.area && <div>{a.area}</div>}
              <a href={directionsUrl(a.lat!, a.lng!)} target="_blank" rel="noreferrer" data-testid={`adventure-directions-${a.id}`}
                style={{ display: "inline-block", marginTop: 6, padding: "5px 10px", borderRadius: 999, background: "#1D3525", color: "#EFE8D3", fontWeight: 600, textDecoration: "none" }}>
                Get directions
              </a>
            </Popup>
          </Marker>
        ))}
      </MapContainer>
      {pinned.some((a) => a.is_favourite) && (
        <div className="pointer-events-none absolute top-3 right-3 z-[500] flex items-center gap-1.5 rounded-full bg-white/90 px-2.5 py-1 text-xs text-forest shadow-sm" data-testid="explore-map-legend">
          <span className="inline-block size-2.5 rounded-full bg-[#C2410C]" /> Saved
          <span className="ml-1.5 inline-block size-2.5 rounded-full bg-forest" /> Other
        </div>
      )}
      {pinned.length === 0 && (
        <div className="pointer-events-none absolute inset-x-0 bottom-3 z-[500] mx-auto w-fit rounded-full bg-white/90 px-3 py-1 text-xs text-sage">No adventures have a map pin yet</div>
      )}
    </div>
  );
}
