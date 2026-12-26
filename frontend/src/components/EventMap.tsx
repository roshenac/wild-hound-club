import { useEffect, useMemo } from "react";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { WhcEvent } from "@/lib/types";
import { directionsUrl } from "@/lib/geo";

const makePin = (color: string, active = false) => L.divIcon({
  className: "",
  html: `<div style="width:${active ? 36 : 29}px;height:${active ? 36 : 29}px;border-radius:50% 50% 50% 0;background:${color};transform:rotate(-45deg);border:3px solid #F5F0E5;box-shadow:0 4px 10px rgba(29,53,37,.35)"></div>`,
  iconSize: [active ? 36 : 29, active ? 36 : 29],
  iconAnchor: [active ? 18 : 14.5, active ? 36 : 29],
  popupAnchor: [0, -28],
});

function FitEvents({ points }: { points: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    if (points.length === 1) map.setView(points[0], 10);
    else if (points.length > 1) map.fitBounds(L.latLngBounds(points), { padding: [35, 35], maxZoom: 10 });
  }, [map, points]);
  return null;
}

function FlyTo({ event }: { event?: WhcEvent }) {
  const map = useMap();
  useEffect(() => {
    if (event?.lat == null || event.lng == null) return;
    map.flyTo([event.lat, event.lng], Math.max(map.getZoom(), 11), { duration: 0.65 });
  }, [event, map]);
  return null;
}

export default function EventMap({ events, selectedId, onSelect }: {
  events: WhcEvent[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const pinned = events.filter((event) => event.lat != null && event.lng != null);
  const signature = pinned.map((event) => `${event.id}:${event.lat}:${event.lng}`).join("|");
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const points = useMemo(() => pinned.map((event) => [event.lat!, event.lng!] as [number, number]), [signature]);
  const selected = pinned.find((event) => event.id === selectedId);
  return (
    <div className="relative z-0 h-[min(68vh,620px)] min-h-[340px] overflow-hidden rounded-[24px] border border-tan shadow-sm" data-testid="booking-event-map">
      <MapContainer center={[54.4, -2.5]} zoom={6} scrollWheelZoom={false} className="h-full w-full">
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <FitEvents points={points} />
        <FlyTo event={selected} />
        {pinned.map((event) => {
          const active = event.id === selectedId;
          const color = event.kind === "assessment" ? "#C2410C" : "#1D3525";
          return (
            <Marker key={event.id} position={[event.lat!, event.lng!]}
              icon={makePin(color, active)} zIndexOffset={active ? 1000 : 0} eventHandlers={{ click: () => onSelect(event.id) }}>
              <Popup>
                <b>{event.title}</b>
                {event.location && <div>{event.location}</div>}
                <a href={directionsUrl(event.lat!, event.lng!)} target="_blank" rel="noreferrer" data-testid={`event-directions-${event.id}`}>Get directions</a>
              </Popup>
            </Marker>
          );
        })}
      </MapContainer>
      {pinned.length === 0 && <div className="pointer-events-none absolute inset-x-3 bottom-3 z-[500] rounded-xl bg-white/90 px-3 py-2 text-center text-sm text-sage shadow">Event map pins will show here when a location has been added.</div>}
    </div>
  );
}
