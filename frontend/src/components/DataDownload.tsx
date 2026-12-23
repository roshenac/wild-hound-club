import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ApiError, apiBlob, apiGet, errorMessage } from "@/lib/api";

export function accountError(error: unknown) {
  const back = window.location.pathname === "/admin" ? "/admin" : "/account";
  if (error instanceof ApiError && error.status === 428) {
    toast.error("For your security, sign in again and retry this action.", {
      duration: 15000,
      action: { label: "Sign in", onClick: () => window.location.assign(`/api/auth/login?reauth=1&redirect_url=${back}`) },
    });
    return;
  }
  toast.error(errorMessage(error));
}

export function VerificationNotice() {
  if (new URLSearchParams(window.location.search).get("verification") !== "failed") return null;
  return <p role="alert" className="my-3 text-sm text-brick">We couldn't verify a recent sign-in. Please contact the club for help.</p>;
}

export function DataDownload() {
  const exportData = useMutation({
    // ZIP with data + photos; the plain JSON file where the server has no ZIP (rollback to the old API)
    mutationFn: async (): Promise<{ blob: Blob; name: string }> => {
      try {
        return { blob: await apiBlob("/me/export/archive"), name: "wild-hound-club-my-data.zip" };
      } catch (e) {
        if (!(e instanceof ApiError) || e.status !== 404) throw e;
        const data = await apiGet<unknown>("/me/export");
        return { blob: new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }), name: "wild-hound-club-my-data.json" };
      }
    },
    onSuccess: ({ blob, name }) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      a.click();
      URL.revokeObjectURL(url);
    },
    onError: accountError,
  });

  return (
    <div className="grid gap-2">
      <Button variant="outline" onClick={() => exportData.mutate()} disabled={exportData.isPending} data-testid="account-export-button">
        <Download className="size-4" /> Download my data
      </Button>
      <p className="text-xs text-sage">Your download includes readable medical and emergency details. Save it on a private device.</p>
    </div>
  );
}
