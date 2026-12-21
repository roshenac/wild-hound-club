import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ApiError, apiBlob, apiGet } from "@/lib/api";
import type { AppConfig, Dog, Overview, Profile } from "@/lib/types";

export const useMe = () =>
  useQuery({
    queryKey: ["me"], queryFn: () => apiGet<Profile>("/me"),
    // a 4xx (e.g. sign-ups closed, account hidden) won't fix itself: show it straight away instead of retrying
    retry: (n, e) => !(e instanceof ApiError && e.status < 500) && n < 3,
  });
export const useDogs = () => useQuery({ queryKey: ["dogs"], queryFn: () => apiGet<Dog[]>("/dogs") });
export const useConfig = () =>
  useQuery({ queryKey: ["config"], queryFn: () => apiGet<AppConfig>("/config"), staleTime: 5 * 60_000 });

export const useOverview = (dogId: string | undefined) =>
  useQuery({
    queryKey: ["overview", dogId],
    queryFn: () => apiGet<Overview>(`/dogs/${dogId}/overview`),
    enabled: !!dogId,
  });

// ---- active dog (per browser) ----
const KEY = "whc.activeDog";

interface ActiveDogCtx {
  dogs: Dog[];
  activeDog: Dog | undefined;
  setActiveDogId: (id: string) => void;
  isLoading: boolean;
  isError: boolean;
}

const Ctx = createContext<ActiveDogCtx | null>(null);

export function ActiveDogProvider({ children }: { children: React.ReactNode }) {
  const { data, isLoading, isError } = useDogs();
  const [storedId, setStoredId] = useState<string | null>(() => localStorage.getItem(KEY));
  const dogs = useMemo(() => (isError ? [] : (data ?? [])), [data, isError]);
  const activeDog = dogs.find((d) => d.id === storedId) ?? dogs[0];
  const value = useMemo(
    () => ({
      dogs,
      activeDog,
      isLoading,
      isError,
      setActiveDogId: (id: string) => {
        localStorage.setItem(KEY, id);
        setStoredId(id);
      },
    }),
    [dogs, activeDog, isLoading, isError],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useActiveDog(): ActiveDogCtx {
  const v = useContext(Ctx);
  if (!v) throw new Error("useActiveDog outside ActiveDogProvider");
  return v;
}

// ---- private dog photo as an object URL ----
export function useDogPhoto(dog: Dog | undefined, version = 0) {
  const { data } = useQuery({
    queryKey: ["dog-photo", dog?.id, version],
    queryFn: () => apiBlob(`/dogs/${dog!.id}/photo`),
    enabled: !!dog?.has_photo,
    staleTime: Infinity,
    retry: false,
  });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) {
      setUrl(null);
      return;
    }
    const u = URL.createObjectURL(data);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [data]);
  return dog?.has_photo ? url : null;
}

export function dogAge(dob: string | null): string {
  if (!dob) return "Age not set";
  const b = new Date(dob);
  const n = new Date();
  let months = (n.getFullYear() - b.getFullYear()) * 12 + (n.getMonth() - b.getMonth());
  if (n.getDate() < b.getDate()) months -= 1;
  if (months < 1) return "Under 1 month";
  if (months < 24) return `${months} month${months === 1 ? "" : "s"}`;
  return `${Math.floor(months / 12)} years`;
}

export const gbp = (n: number | undefined) =>
  n === undefined ? "—" : new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" }).format(n);
