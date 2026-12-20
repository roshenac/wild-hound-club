import { toast } from "sonner";
import { ApiError, apiBlob } from "@/lib/api";

// Fetches the private PDF through the backend and saves it on the device.
export async function downloadCertificate(podId: string, dogName: string): Promise<void> {
  try {
    const blob = await apiBlob(`/pods/${podId}/certificate`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `wild-hound-certificate-${dogName.replace(/[^\w-]+/g, "") || "dog"}.pdf`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast.success("Certificate downloaded");
  } catch (e) {
    toast.error(
      e instanceof ApiError && e.status === 403
        ? "The certificate unlocks once every weekly check-in is complete."
        : "The certificate couldn't be downloaded. Please try again.",
    );
  }
}
