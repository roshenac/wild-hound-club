import { Dog as DogIcon } from "lucide-react";
import { useDogPhoto } from "@/lib/hooks";
import type { Dog } from "@/lib/types";
import { cn } from "@/lib/utils";

export function DogAvatar({ dog, className, version }: { dog: Dog | undefined; className?: string; version?: number }) {
  const url = useDogPhoto(dog, version);
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full border border-tan bg-cream text-forest",
        className ?? "size-8",
      )}
    >
      {url ? (
        <img src={url} alt={dog ? `${dog.name}` : ""} className="size-full object-cover" />
      ) : (
        <DogIcon className="size-1/2" aria-hidden />
      )}
    </span>
  );
}
