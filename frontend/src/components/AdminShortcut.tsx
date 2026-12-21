import { Zap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useMe } from "@/lib/hooks";

export const useIsAdmin = () => useMe().data?.role === "admin";

/** Admin-only shortcut that performs a paid action without taking payment. Renders nothing for members. */
export function AdminFreeButton({ label, onClick, pending, disabled, testId, className }: {
  label: string; onClick: () => void; pending?: boolean; disabled?: boolean; testId: string; className?: string;
}) {
  if (!useIsAdmin()) return null;
  return (
    <Button type="button" variant="outline" size="sm" disabled={disabled || pending} onClick={onClick} data-testid={testId}
      title="Admin shortcut: no payment is taken"
      className={`border-dashed border-[#B8892B] text-[#8A6418] hover:bg-[#F6EBD3] ${className ?? ""}`}>
      <Zap className="size-3.5" /> {pending ? "Working…" : `Admin: ${label}`}
    </Button>
  );
}
