import { useId, useMemo, useRef, useState } from "react";
import { Check, Plus } from "lucide-react";
import { Input } from "@/components/ui/input";
import { BREEDS } from "@/lib/breeds";
import { cn } from "@/lib/utils";

/** Type-ahead breed picker: suggests listed breeds as you type, and keeps any custom breed the owner types. */
export function BreedInput({ id, value, onChange, testId }: { id: string; value: string; onChange: (v: string) => void; testId: string }) {
  const [open, setOpen] = useState(false);
  const [hi, setHi] = useState(0);
  const listId = useId();
  const blurTimer = useRef<number | null>(null);
  const q = value.trim().toLowerCase();
  const matches = useMemo(() => {
    const all = q ? BREEDS.filter((b) => b.toLowerCase().includes(q)) : BREEDS;
    return [...all].sort((a, b) => Number(!a.toLowerCase().startsWith(q)) - Number(!b.toLowerCase().startsWith(q))).slice(0, 8);
  }, [q]);
  const exact = BREEDS.some((b) => b.toLowerCase() === q);
  const options = [...matches.map((b) => ({ label: b, custom: false })), ...(q && !exact ? [{ label: value.trim(), custom: true }] : [])];
  const pick = (v: string) => { onChange(v); setOpen(false); };

  return (
    <div className="relative">
      <Input
        id={id} maxLength={80} value={value} autoComplete="off" placeholder="Start typing, e.g. Border Collie"
        role="combobox" aria-expanded={open} aria-controls={listId} aria-autocomplete="list"
        onChange={(e) => { onChange(e.target.value); setOpen(true); setHi(0); }}
        onFocus={() => setOpen(true)}
        onBlur={() => { blurTimer.current = window.setTimeout(() => setOpen(false), 150); }}
        onKeyDown={(e) => {
          if (!open || !options.length) return;
          if (e.key === "ArrowDown") { e.preventDefault(); setHi((h) => (h + 1) % options.length); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => (h - 1 + options.length) % options.length); }
          else if (e.key === "Enter") { e.preventDefault(); pick(options[hi].label); }
          else if (e.key === "Escape") setOpen(false);
        }}
        data-testid={testId}
      />
      {open && options.length > 0 && (
        <ul id={listId} role="listbox" className="absolute inset-x-0 top-full z-50 mt-1 max-h-64 overflow-y-auto rounded-xl border border-tan bg-white p-1 shadow-lg" data-testid={`${testId}-options`}>
          {options.map((o, i) => (
            <li key={`${o.custom}-${o.label}`} role="option" aria-selected={i === hi}
              onMouseDown={(e) => e.preventDefault()} onClick={() => pick(o.label)} onMouseEnter={() => setHi(i)}
              className={cn("flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-forest", i === hi && "bg-cream")}
              data-testid={o.custom ? `${testId}-custom-option` : `${testId}-option`}>
              {o.custom ? <Plus className="size-4 text-sage" /> : <Check className={cn("size-4", o.label === value ? "text-forest" : "text-transparent")} />}
              {o.custom ? <span>Use “<b>{o.label}</b>” (not listed)</span> : o.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
