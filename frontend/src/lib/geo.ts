export type LatLng = [number, number];

export function km(a: LatLng, b: LatLng): number {
  const r = Math.PI / 180;
  const h = Math.sin(((b[0] - a[0]) * r) / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(((b[1] - a[1]) * r) / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.sqrt(h));
}

export const routeLength = (pts: LatLng[]) => pts.reduce((sum, p, i) => (i ? sum + km(pts[i - 1], p) : 0), 0);

/** Track (or route) points from a GPX file, thinned to at most `max` points. */
export function parseGpx(text: string, max = 1500): LatLng[] {
  const doc = new DOMParser().parseFromString(text, "application/xml");
  if (doc.querySelector("parsererror")) throw new Error("That file isn't a valid GPX file");
  let nodes = Array.from(doc.getElementsByTagName("trkpt"));
  if (!nodes.length) nodes = Array.from(doc.getElementsByTagName("rtept"));
  const pts = nodes
    .map((n) => [Number(n.getAttribute("lat")), Number(n.getAttribute("lon"))] as LatLng)
    .filter(([la, lo]) => Number.isFinite(la) && Number.isFinite(lo) && la >= 49 && la <= 61.5 && lo >= -9 && lo <= 2.5);
  if (pts.length < 2) throw new Error("No UK route points found in that GPX file");
  const step = Math.ceil(pts.length / max);
  const thin = pts.filter((_, i) => i % step === 0);
  if (thin[thin.length - 1] !== pts[pts.length - 1]) thin.push(pts[pts.length - 1]);
  return thin.map(([la, lo]) => [Math.round(la * 1e5) / 1e5, Math.round(lo * 1e5) / 1e5]);
}

export const directionsUrl = (lat: number, lng: number) => `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`;

/** Download a route as a .gpx file (for OS Maps, Komoot, Garmin…). */
export function downloadGpx(name: string, pts: LatLng[]) {
  const esc = (s: string) => s.replace(/[<>&"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const body = pts.map(([la, lo]) => `<trkpt lat="${la}" lon="${lo}"/>`).join("");
  const xml = `<?xml version="1.0" encoding="UTF-8"?><gpx version="1.1" creator="Wild Hound Club" xmlns="http://www.topografix.com/GPX/1/1"><metadata><name>${esc(name)}</name></metadata><trk><name>${esc(name)}</name><trkseg>${body}</trkseg></trk></gpx>`;
  const url = URL.createObjectURL(new Blob([xml], { type: "application/gpx+xml" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name.replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "").toLowerCase() || "route"}.gpx`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
