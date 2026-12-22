import { useEffect, useState } from "react";
import { ContactDetails } from "@/components/ContactDetails";
import { useQuery } from "@tanstack/react-query";
import { Download, Smartphone } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { EmptyState, PageHeader } from "@/components/ui-kit";
import { apiBlob, apiGet } from "@/lib/api";
import { useInstallPrompt } from "@/lib/pwa";
import type { AboutContent, AboutSection } from "@/lib/types";

export function useAboutContent() {
  return useQuery({ queryKey: ["about"], queryFn: () => apiGet<AboutContent>("/content/about") });
}

function AttachedImage({ id, alt }: { id: string; alt: string }) {
  const { data } = useQuery({ queryKey: ["admin-file", id], queryFn: () => apiBlob(`/files/${id}`), staleTime: Infinity, retry: false });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    const u = URL.createObjectURL(data);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [data]);
  if (!url) return <div className="mt-3 h-40 animate-pulse rounded-xl bg-cream" />;
  return <img src={url} alt={alt} className="mt-3 max-h-80 w-full rounded-xl object-cover" data-testid={`about-image-${id}`} />;
}

export async function downloadFile(id: string, name: string) {
  try {
    const blob = await apiBlob(`/files/${id}`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  } catch {
    toast.error("That file couldn't be downloaded. Please try again.");
  }
}

function SectionBody({ s }: { s: AboutSection }) {
  return (
    <>
      {s.body && !s.body.startsWith("PLACEHOLDER") && <p className="whitespace-pre-line">{s.body}</p>}
      {s.id === "contact" && <ContactDetails />}
      {s.file_id && s.file_type.startsWith("image/") && <AttachedImage id={s.file_id} alt={s.title} />}
      {s.file_id && !s.file_type.startsWith("image/") && (
        <Button variant="outline" size="sm" className="mt-3" onClick={() => void downloadFile(s.file_id!, s.file_name)} data-testid={`about-download-${s.id}`}>
          <Download className="size-4" /> Download {s.file_name}
        </Button>
      )}
    </>
  );
}

function InstallBody() {
  const { canInstall, installed, install } = useInstallPrompt();
  return (
    <>
      <p>
        iPhone: open this site in Safari, tap Share, then “Add to Home Screen”. Android: open in Chrome, tap the ⋮ menu, then “Install app”. Once installed you can
        check your progress and log practice without signal — logs sync when you're back online.
      </p>
      {installed ? (
        <p className="mt-3 font-medium text-forest" data-testid="about-installed">You're using the installed app.</p>
      ) : (
        canInstall && (
          <Button className="mt-3" size="sm" onClick={() => void install()} data-testid="about-install-button">
            <Smartphone className="size-4" /> Install Wild Hound Club
          </Button>
        )
      )}
    </>
  );
}

export default function About() {
  const { data, isError, isLoading } = useAboutContent();
  const sections = [
    ...(data?.sections ?? []).map((s) => ({ id: s.id, title: s.title, body: <SectionBody s={s} /> })),
    { id: "install", title: "Install on Your Phone", body: <InstallBody /> },
  ];
  return (
    <div>
      <PageHeader title="About & FAQ" />
      {isError && <EmptyState testId="about-error">About content couldn't load. Please refresh.</EmptyState>}
      {isLoading && <div className="h-40 animate-pulse rounded-[14px] bg-cream" />}
      <div className="grid gap-3">
        {!isLoading &&
          sections.map((s) => (
            <details key={s.id} className="group rounded-[14px] border border-tan bg-white" data-testid={`about-section-${s.id}`}>
              <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3.5 font-heading text-lg text-forest">
                {s.title}
                <span className="text-sage transition-transform duration-200 group-open:rotate-45">+</span>
              </summary>
              <div className="px-4 pb-4 text-sm leading-relaxed text-sage">{s.body}</div>
            </details>
          ))}
      </div>
    </div>
  );
}
