import { useEffect } from "react";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Adventure } from "@/lib/types";

const pin = L.divIcon({
  className: "",
  html: '<div style="width:26px;height:26px;border-radius:50% 50% 50% 0;background:#1D3525;transform:rotate(-45deg);border:3px solid #EFE8D3;box-shadow:0 4px 10px rgba(29,53,37,.35)"></div>',
  iconSize: [26, 26],
  iconAnchor: [13, 26],
  popupAnchor: [0, -24],
});

function FitBounds({ points }: { points: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    if (points.length === 1) map.setView(points[0], 11);
    else if (points.length > 1) map.fitBounds(L.latLngBounds(points), { padding: [30, 30], maxZoom: 12 });
  }, [map, points]);
  return null;
}

/** OpenStreetMap with a pin for each adventure that has a location. */
export default function AdventureMap({ adventures, onSelect }: { adventures: Adventure[]; onSelect: (id: string) => void }) {
  const pinned = adventures.filter((a) => a.lat != null && a.lng != null);
  const points = pinned.map((a) => [a.lat!, a.lng!] as [number, number]);
  return (
    <div className="relative z-0 mb-5 h-72 overflow-hidden rounded-[14px] border border-tan sm:h-96" data-testid="explore-map">
      <MapContainer center={[54.3, -2.5]} zoom={5} scrollWheelZoom={false} className="h-full w-full">
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <FitBounds points={points} />
        {pinned.map((a) => (
          <Marker key={a.id} position={[a.lat!, a.lng!]} icon={pin} eventHandlers={{ click: () => onSelect(a.id) }}>
            <Popup>
              <b>{a.title}</b>
              {a.area && <div>{a.area}</div>}
            </Popup>
          </Marker>
        ))}
      </MapContainer>
      {pinned.length === 0 && (
        <div className="pointer-events-none absolute inset-x-0 bottom-3 z-[500] mx-auto w-fit rounded-full bg-white/90 px-3 py-1 text-xs text-sage">No adventures have a map pin yet</div>
      )}
    </div>
  );
}
