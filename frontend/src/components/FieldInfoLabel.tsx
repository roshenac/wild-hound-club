import { Info } from "lucide-react";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

export function FieldInfoLabel({ htmlFor, label, note, testId }: {
  htmlFor?: string;
  label: string;
  note: string;
  testId?: string;
}) {
  return (
    <div className="flex items-center gap-1.5">
      <Label htmlFor={htmlFor}>{label}</Label>
      <Popover>
        <PopoverTrigger type="button" aria-label={`More information about ${label}`} data-testid={testId}
          className="inline-flex size-6 items-center justify-center rounded-full text-sage transition-colors hover:bg-cream hover:text-forest focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest">
          <Info className="size-4" />
        </PopoverTrigger>
        <PopoverContent align="start" className="w-64 text-sm leading-relaxed text-forest">{note}</PopoverContent>
      </Popover>
    </div>
  );
}
