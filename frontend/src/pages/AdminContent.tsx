import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { ArrowDown, ArrowUp, FileText, ImageIcon, Plus, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, Panel } from "@/components/ui-kit";
import { apiDelete, apiGet, apiPut, apiUpload, errorMessage } from "@/lib/api";
import { downloadFile, useAboutContent } from "@/pages/About";
import type { AboutContent, AboutSection, AdminFile } from "@/lib/types";

const NONE = "__none__";
const kb = (n: number) => (n > 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const slugify = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 32) || "section";

function useAdminFiles() {
  return useQuery({ queryKey: ["admin-files"], queryFn: () => apiGet<AdminFile[]>("/admin/files") });
}

export function AdminFiles() {
  const qc = useQueryClient();
  const { data: files, isError } = useAdminFiles();
  const input = useRef<HTMLInputElement>(null);
  const upload = useMutation({
    mutationFn: async (list: File[]) => {
      for (const f of list) {
        const fd = new FormData();
        fd.append("file", f);
        await apiUpload<AdminFile>("/admin/files", fd);
      }
    },
    onSuccess: async (_d, list) => {
      await qc.invalidateQueries({ queryKey: ["admin-files"] });
      toast.success(`${list.length} file${list.length === 1 ? "" : "s"} uploaded`);
    },
    onError: async (e) => {
      await qc.invalidateQueries({ queryKey: ["admin-files"] });
      toast.error(errorMessage(e));
    },
    onSettled: () => {
      if (input.current) input.current.value = "";
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => apiDelete(`/admin/files/${id}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["admin-files"] });
      toast.success("File removed");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Panel testId="admin-files-panel">
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-forest">File library</h2>
        <Button size="sm" className="ml-auto" disabled={upload.isPending} onClick={() => input.current?.click()} data-testid="admin-files-upload-button">
          <Upload className="size-4" /> {upload.isPending ? "Uploading…" : "Upload files"}
        </Button>
        <input
          ref={input}
          type="file"
          multiple
          hidden
          accept="image/jpeg,image/png,image/webp,application/pdf"
          onChange={(e) => {
            const list = Array.from(e.target.files ?? []);
            if (list.length) upload.mutate(list);
          }}
          data-testid="admin-files-input"
        />
      </div>
      <p className="mb-3 text-xs text-sage">Images (JPG, PNG, WebP) and PDFs up to 20 MB. Attach them to About sections below — any signed-in member can view attached files.</p>
      {isError && <EmptyState>Files couldn't load.</EmptyState>}
      {files?.length === 0 && <EmptyState testId="admin-files-empty">No files yet. Upload a packing guide, photos or documents.</EmptyState>}
      <ul className="grid gap-2">
        {files?.map((f) => (
          <li key={f.id} className="flex items-center gap-3 rounded-xl border border-tan px-3 py-2" data-testid={`admin-file-${f.id}`}>
            {f.content_type.startsWith("image/") ? <ImageIcon className="size-5 text-sage" /> : <FileText className="size-5 text-sage" />}
            <button className="min-w-0 flex-1 truncate text-left text-sm font-medium text-forest hover:underline" onClick={() => void downloadFile(f.id, f.name)} data-testid={`admin-file-download-${f.id}`}>
              {f.name}
            </button>
            <span className="hidden text-xs text-sage sm:inline">
              {kb(f.size)} · {format(new Date(f.created_at), "dd/MM/yyyy")}
            </span>
            <Button size="icon-sm" variant="ghost" aria-label={`Remove ${f.name}`} disabled={remove.isPending} onClick={() => remove.mutate(f.id)} data-testid={`admin-file-delete-${f.id}`}>
              <Trash2 className="size-4" />
            </Button>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function AdminAbout() {
  const qc = useQueryClient();
  const { data } = useAboutContent();
  const { data: files } = useAdminFiles();
  const [sections, setSections] = useState<AboutSection[] | null>(null);
  useEffect(() => {
    if (data && sections === null) setSections(data.sections);
  }, [data, sections]);
  const save = useMutation({
    mutationFn: () => apiPut<AboutContent>("/admin/content/about", { sections }),
    onSuccess: (c) => {
      qc.setQueryData(["about"], c);
      setSections(c.sections);
      toast.success("About page saved");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const dirty = !!data && !!sections && JSON.stringify(data.sections) !== JSON.stringify(sections);
  const patch = (i: number, p: Partial<AboutSection>) => setSections((cur) => cur!.map((s, j) => (j === i ? { ...s, ...p } : s)));
  const move = (i: number, d: -1 | 1) =>
    setSections((cur) => {
      const next = [...cur!];
      [next[i], next[i + d]] = [next[i + d], next[i]];
      return next;
    });
  const fileNames = Object.fromEntries((files ?? []).map((f) => [f.id, f.name]));

  return (
    <Panel testId="admin-about-panel">
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-forest">About page</h2>
        <span className="text-xs text-sage" data-testid="admin-about-state">{dirty ? "Unsaved changes" : "All changes saved"}</span>
        <Button size="sm" className="ml-auto" disabled={!dirty || save.isPending} onClick={() => save.mutate()} data-testid="admin-about-save-button">
          {save.isPending ? "Saving…" : "Save About page"}
        </Button>
      </div>
      <p className="mb-4 text-xs text-sage">The “Install on Your Phone” section is always shown last and isn't editable.</p>
      {!sections && <div className="h-32 animate-pulse rounded-xl bg-cream" />}
      <ol className="grid gap-3">
        {sections?.map((s, i) => (
          <li key={s.id} className="grid gap-2 rounded-xl border border-tan p-3" data-testid={`admin-about-section-${s.id}`}>
            <div className="flex items-center gap-2">
              <Input value={s.title} maxLength={120} onChange={(e) => patch(i, { title: e.target.value })} aria-label="Section title" data-testid={`admin-about-title-${s.id}`} />
              <Button size="icon-sm" variant="ghost" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)} data-testid={`admin-about-up-${s.id}`}>
                <ArrowUp className="size-4" />
              </Button>
              <Button size="icon-sm" variant="ghost" aria-label="Move down" disabled={i === sections.length - 1} onClick={() => move(i, 1)} data-testid={`admin-about-down-${s.id}`}>
                <ArrowDown className="size-4" />
              </Button>
              <Button size="icon-sm" variant="ghost" aria-label="Remove section" onClick={() => setSections(sections.filter((_, j) => j !== i))} data-testid={`admin-about-remove-${s.id}`}>
                <Trash2 className="size-4" />
              </Button>
            </div>
            <Textarea rows={4} maxLength={5000} value={s.body} onChange={(e) => patch(i, { body: e.target.value })} aria-label="Section text" data-testid={`admin-about-body-${s.id}`} />
            <div className="grid gap-1.5 sm:max-w-sm">
              <Label className="text-xs text-sage">Attached file</Label>
              <Select value={s.file_id ?? NONE} onValueChange={(v: string) => patch(i, { file_id: v === NONE ? null : v })}>
                <SelectTrigger size="sm" className="w-full" data-testid={`admin-about-file-${s.id}`}>
                  <SelectValue>{(v) => (v === NONE ? "No file" : (fileNames[v as string] ?? s.file_name ?? "File"))}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>No file</SelectItem>
                  {files?.map((f) => (
                    <SelectItem key={f.id} value={f.id}>
                      {f.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </li>
        ))}
      </ol>
      {sections && (
        <Button
          variant="outline"
          size="sm"
          className="mt-3"
          disabled={sections.length >= 30}
          onClick={() => {
            const base = slugify(`section-${sections.length + 1}`);
            let id = base;
            for (let n = 2; sections.some((x) => x.id === id); n++) id = `${base}-${n}`;
            setSections([...sections, { id, title: "New section", body: "", file_id: null, file_name: "", file_type: "" }]);
          }}
          data-testid="admin-about-add-button"
        >
          <Plus className="size-4" /> Add section
        </Button>
      )}
    </Panel>
  );
}

export function AdminContent() {
  return (
    <div className="grid gap-4">
      <AdminAbout />
      <AdminFiles />
    </div>
  );
}
