import { useEffect } from "react";
import { ProductImage } from "@/pages/Shop";
import photos from "@/lib/walkPhotos.json";
import type { Adventure } from "@/lib/types";

type Walk = Pick<Adventure, "seed_key" | "image_file_id" | "title" | "terrain" | "area" | "description">;

export function cataloguePhoto(key: Walk["seed_key"]) {
  return key && Object.hasOwn(photos, key) ? photos[key as keyof typeof photos] : null;
}

export function AdventurePhoto({ walk, compact = false }: { walk: Walk; compact?: boolean }) {
  const photo = cataloguePhoto(walk.seed_key);
  const size = compact ? "size-12 shrink-0 rounded-lg" : "aspect-[16/9] w-full";
  if (walk.image_file_id || !photo) {
    return <ProductImage fileId={walk.image_file_id} alt={walk.title} kind="adventure" compact={compact}
      hint={`${walk.terrain} ${walk.area} ${walk.description}`} className={size} />;
  }

  const image = <img loading="lazy" decoding="async" className={`${size} object-cover bg-cream`}
    src={photo.src} alt={photo.alt} />;
  if (compact) return <a className="shrink-0" href={`/walk-photos#${walk.seed_key}`} target="_blank" rel="noreferrer"
    title={`${photo.title} · ${photo.author} · ${photo.licence} · cropped preview`}>{image}</a>;

  return (
    <figure>
      {image}
      <figcaption className="flex flex-wrap items-baseline gap-x-1 bg-canvas px-4 py-1.5 text-xs leading-5 text-sage">
        <a className="underline underline-offset-2 hover:text-forest" href={photo.source} target="_blank"
          rel="noreferrer" title={photo.title}>Photo by {photo.author}</a>
        <span>·</span>
        <a className="underline underline-offset-2 hover:text-forest" href={photo.licenceUrl}
          target="_blank" rel="noreferrer">{photo.licence}</a>
        <span>· cropped</span>
        <a className="ml-auto underline underline-offset-2 hover:text-forest" href={`/walk-photos#${walk.seed_key}`}
          target="_blank" rel="noreferrer" aria-label={`Photo credits for ${walk.title}`}>Credits</a>
      </figcaption>
    </figure>
  );
}

export function WalkPhotoCredits() {
  useEffect(() => {
    document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, []);
  return (
    <main className="mx-auto max-w-4xl px-5 py-10 text-forest">
      <p className="text-sm font-semibold text-sage">Wild Hound Club · Explore</p>
      <h1 className="my-3 font-heading text-3xl">Walk photography</h1>
      <p className="mb-6 text-sm">Photographs sourced from Wikimedia Commons. Explore displays resized, cropped previews.
        Each crop carries the licence shown with its original photograph.</p>
      {Object.entries(photos).map(([key, photo]) => (
        <article key={key} id={key} className="mb-4 flex scroll-mt-4 flex-col gap-4 rounded-xl border border-tan bg-white p-4 target:ring-2 target:ring-forest sm:flex-row">
          <img className="w-full self-center rounded-lg sm:w-48" src={photo.src} alt={photo.alt} loading="lazy" />
          <div className="min-w-0 self-center wrap-anywhere">
            <h2 className="font-semibold">{photo.alt}</h2>
            <p className="my-1 text-sm">Photo by {photo.author} · {photo.licence}</p>
            <a className="block text-sm underline" href={photo.source}>{photo.title}</a>
            {photo.licence !== "Public domain" && <a className="text-sm text-sage underline" href={photo.licenceUrl}>{photo.licenceUrl}</a>}
          </div>
        </article>
      ))}
    </main>
  );
}
