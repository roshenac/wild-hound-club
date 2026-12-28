import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";

const VIEWPORT = 288;
const OUTPUT_SIZE = 1024;

type Pan = { x: number; y: number };
type Drag = { pointerId: number; startX: number; startY: number; pan: Pan };

/** Lets members choose a square crop before a profile or dog photo is uploaded. */
export function PhotoCropDialog({
  file,
  open,
  title,
  onCancel,
  onCrop,
}: {
  file: File | null;
  open: boolean;
  title: string;
  onCancel: () => void;
  onCrop: (file: File) => void;
}) {
  const [bitmap, setBitmap] = useState<ImageBitmap | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<Pan>({ x: 0, y: 0 });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const drag = useRef<Drag | null>(null);
  const viewportRef = useRef<HTMLDivElement>(null);
  const [viewportSize, setViewportSize] = useState(VIEWPORT);

  useEffect(() => {
    const element = viewportRef.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const size = Math.round(entry.contentRect.width);
      if (size > 0) setViewportSize(size);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let cancelled = false;
    let loaded: ImageBitmap | null = null;
    setBitmap(null);
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setError("");
    if (!open || !file) return;

    createImageBitmap(file, { imageOrientation: "from-image" }).then((image) => {
      loaded = image;
      if (cancelled) image.close();
      else setBitmap(image);
    }).catch(() => {
      if (!cancelled) setError("This photo couldn’t be opened here. Please choose another image.");
    });

    return () => {
      cancelled = true;
      loaded?.close();
    };
  }, [file, open]);

  useEffect(() => {
    if (!open || !file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file, open]);

  const baseWidth = bitmap ? Math.max(viewportSize, viewportSize * bitmap.width / bitmap.height) : viewportSize;
  const baseHeight = bitmap ? Math.max(viewportSize, viewportSize * bitmap.height / bitmap.width) : viewportSize;
  const boundedPan = (next: Pan, scale = zoom): Pan => ({
    x: Math.max(-(baseWidth * scale - viewportSize) / 2, Math.min((baseWidth * scale - viewportSize) / 2, next.x)),
    y: Math.max(-(baseHeight * scale - viewportSize) / 2, Math.min((baseHeight * scale - viewportSize) / 2, next.y)),
  });

  const crop = async () => {
    if (!bitmap || !file) return;
    setBusy(true);
    setError("");
    try {
      const scale = Math.max(viewportSize / bitmap.width, viewportSize / bitmap.height) * zoom;
      const sourceSide = viewportSize / scale;
      const left = (bitmap.width - sourceSide) / 2 - pan.x / scale;
      const top = (bitmap.height - sourceSide) / 2 - pan.y / scale;
      const canvas = document.createElement("canvas");
      canvas.width = OUTPUT_SIZE;
      canvas.height = OUTPUT_SIZE;
      const context = canvas.getContext("2d");
      if (!context) throw new Error("canvas unavailable");
      context.drawImage(bitmap, left, top, sourceSide, sourceSide, 0, 0, OUTPUT_SIZE, OUTPUT_SIZE);
      const blob = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob((result) => result ? resolve(result) : reject(new Error("crop failed")), "image/jpeg", 0.9);
      });
      const name = file.name.replace(/\.[^.]+$/, "") || "photo";
      onCrop(new File([blob], `${name}.jpg`, { type: "image/jpeg", lastModified: Date.now() }));
    } catch {
      setError("That photo couldn’t be cropped. Please try another image.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(isOpen) => { if (!isOpen) onCancel(); }}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-sm" data-testid="photo-crop-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-forest">Crop {title.toLowerCase()}</DialogTitle>
          <DialogDescription>Drag the photo to position it, then adjust the zoom.</DialogDescription>
        </DialogHeader>
        <div ref={viewportRef} className="relative mx-auto overflow-hidden rounded-full bg-black/90 touch-none" style={{ width: "min(100%, 18rem)", aspectRatio: "1 / 1" }}
          data-testid="photo-crop-viewport"
          onPointerDown={(event) => {
            if (!bitmap) return;
            event.currentTarget.setPointerCapture(event.pointerId);
            drag.current = { pointerId: event.pointerId, startX: event.clientX, startY: event.clientY, pan };
          }}
          onPointerMove={(event) => {
            const current = drag.current;
            if (!current || current.pointerId !== event.pointerId) return;
            setPan(boundedPan({ x: current.pan.x + event.clientX - current.startX, y: current.pan.y + event.clientY - current.startY }));
          }}
          onPointerUp={(event) => {
            if (drag.current?.pointerId === event.pointerId) drag.current = null;
          }}
          onPointerCancel={() => { drag.current = null; }}>
          {bitmap && (
            <img alt="Photo being cropped" draggable={false}
              src={previewUrl ?? undefined}
              className="pointer-events-none absolute max-w-none select-none"
              style={{ left: "50%", top: "50%", width: baseWidth * zoom, height: baseHeight * zoom,
                transform: `translate(calc(-50% + ${pan.x}px), calc(-50% + ${pan.y}px))` }} />
          )}
          {!bitmap && !error && <p className="grid size-full place-items-center text-sm text-white">Preparing photo…</p>}
          <div className="pointer-events-none absolute inset-0 rounded-full border-2 border-white/80 shadow-[0_0_0_999px_rgba(0,0,0,.2)]" aria-hidden="true" />
        </div>
        <div className="grid gap-2">
          <Label htmlFor="photo-crop-zoom">Zoom</Label>
          <input id="photo-crop-zoom" type="range" min="1" max="3" step="0.05" value={zoom} disabled={!bitmap}
            onChange={(event) => {
              const nextZoom = Number(event.target.value);
              setZoom(nextZoom);
              setPan((current) => boundedPan(current, nextZoom));
            }}
            className="w-full accent-forest" data-testid="photo-crop-zoom" />
        </div>
        {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
        <DialogFooter>
          <Button type="button" variant="outline" disabled={busy} onClick={onCancel}>Cancel</Button>
          <Button type="button" disabled={!bitmap || busy} onClick={() => void crop()} data-testid="photo-crop-confirm">
            {busy ? "Preparing…" : "Use photo"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
