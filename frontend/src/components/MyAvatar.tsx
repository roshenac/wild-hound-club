import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiBlob } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import { cn } from "@/lib/utils";

export const MY_PHOTO_KEY = ["my-photo"];

/** The signed-in member's own profile photo, falling back to their initials. */
export function MyAvatar({ className }: { className?: string }) {
  const { data: me } = useMe();
  const { data } = useQuery({ queryKey: MY_PHOTO_KEY, queryFn: () => apiBlob("/me/photo"), enabled: !!me?.has_photo, staleTime: Infinity, retry: false });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data || !me?.has_photo) { setUrl(null); return; }
    const u = URL.createObjectURL(data);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [data, me?.has_photo]);
  const initials = ((me?.first_name?.[0] ?? "") + (me?.last_name?.[0] ?? "")).toUpperCase() || (me?.email?.[0]?.toUpperCase() ?? "•");
  return (
    <span className={cn("flex size-9 items-center justify-center overflow-hidden rounded-full bg-forest text-xs font-semibold text-cream", className)} data-testid="my-avatar">
      {url ? <img src={url} alt="" className="size-full object-cover" data-testid="my-avatar-photo" /> : initials}
    </span>
  );
}
