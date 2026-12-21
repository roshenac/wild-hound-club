import { toast } from "sonner";
import { ApiError, apiBlob } from "@/lib/api";

// Fetches a private certificate PDF through the backend and saves it on the device.
async function download(path: string, fileName: string, lockedMsg: string): Promise<void> {
  try {
    const blob = await apiBlob(path);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast.success("Certificate downloaded");
  } catch (e) {
    toast.error(e instanceof ApiError && e.status === 403 ? lockedMsg : "The certificate couldn't be downloaded. Please try again.");
  }
}

const safe = (s: string) => s.replace(/[^\w-]+/g, "") || "dog";

export const downloadCertificate = (podId: string, dogName: string) =>
  download(`/pods/${podId}/certificate`, `wild-hound-certificate-${safe(dogName)}.pdf`, "The certificate unlocks once every weekly check-in is complete.");

export const downloadSkillCertificate = (dogId: string, slug: string, dogName: string) =>
  download(`/dogs/${dogId}/skills/${slug}/certificate`, `wild-hound-${slug}-${safe(dogName)}.pdf`, "The certificate unlocks once all four levels are complete.");
