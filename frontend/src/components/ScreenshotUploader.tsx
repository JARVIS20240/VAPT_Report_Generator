import { useRef, useState, type ChangeEvent } from "react";
import { Loader2, Sparkles, Trash2 } from "lucide-react";
import { DeleteModal } from "@/components/DeleteModal";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AxiosError } from "axios";
import {
  DndContext,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  rectSortingStrategy,
  useSortable,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";

import { useNotification } from "@/lib/notifications";
import { api } from "@/lib/api";
import { formatCaptionErrorMessage, generateImageCaption } from "@/lib/ai";
import type { FindingRecord, FindingScreenshotRecord } from "@/lib/types";

interface Props {
  reportId: number;
  findingId: number;
  screenshots: FindingScreenshotRecord[];
  disabled?: boolean;
}

export function ScreenshotUploader({
  reportId,
  findingId,
  screenshots,
  disabled = false,
}: Props) {
  const qc = useQueryClient();
  const { notify } = useNotification();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
  );

  const findingKey = ["finding", reportId, findingId];

  const uploadMut = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append("image", file);
      const { data } = await api.post<FindingScreenshotRecord>(
        `/reports/${reportId}/findings/${findingId}/screenshots/`,
        fd,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      return data;
    },
    onSuccess: () => {
      notify({ type: "success", message: "Screenshot uploaded successfully." });
      qc.invalidateQueries({ queryKey: findingKey });
    },
    onError: (e) => {
      const body = (e as AxiosError<{ image?: string; detail?: string }>).response?.data;
      notify({ type: "error", message: body?.image ?? body?.detail ?? "Upload failed." });
    },
  });

  const captionMut = useMutation({
    mutationFn: async ({ id, caption }: { id: number; caption: string }) => {
      const { data } = await api.patch<FindingScreenshotRecord>(
        `/reports/${reportId}/findings/${findingId}/screenshots/${id}/`,
        { caption },
      );
      return data;
    },
    onSuccess: () => {
      notify({ type: "success", message: "Changes saved successfully." });
      qc.invalidateQueries({ queryKey: findingKey });
    },
    onError: () => {
      notify({ type: "error", message: "Failed to save caption." });
    },
  });

  const deleteMut = useMutation({
    mutationFn: async (id: number) => {
      await api.delete(
        `/reports/${reportId}/findings/${findingId}/screenshots/${id}/`,
      );
    },
    onSuccess: () => {
      notify({ type: "success", message: "Screenshot deleted successfully." });
      qc.invalidateQueries({ queryKey: findingKey });
    },
    onError: () => {
      notify({ type: "error", message: "Failed to delete screenshot." });
    },
  });

  const reorderMut = useMutation({
    mutationFn: async (order: number[]) => {
      const { data } = await api.post<FindingScreenshotRecord[]>(
        `/reports/${reportId}/findings/${findingId}/screenshots/reorder/`,
        { order },
      );
      return data;
    },
    onMutate: async (order) => {
      await qc.cancelQueries({ queryKey: findingKey });
      const previous = qc.getQueryData<FindingRecord>(findingKey);
      if (previous) {
        const byId = new Map<number, FindingScreenshotRecord>(
          previous.screenshots.map((s: FindingScreenshotRecord) => [s.id, s])
        );
        const reordered = order
          .map((sid, idx) => {
            const s = byId.get(sid);
            return s ? { ...s, order: idx + 1 } : null;
          })
          .filter((s): s is FindingScreenshotRecord => s !== null);
        qc.setQueryData<FindingRecord>(findingKey, {
          ...previous,
          screenshots: reordered,
        });
      }
      return { previous };
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.previous) qc.setQueryData(findingKey, ctx.previous);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: findingKey }),
  });

  function pickFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    uploadMut.mutate(file);
  }

  function onDragEnd(e: DragEndEvent) {
    const { active, over } = e;
    if (!over || active.id === over.id) return;
    const ids = screenshots.map((s) => s.id);
    const oldIdx = ids.indexOf(Number(active.id));
    const newIdx = ids.indexOf(Number(over.id));
    if (oldIdx < 0 || newIdx < 0) return;
    const next = arrayMove(ids, oldIdx, newIdx);
    reorderMut.mutate(next);
  }

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-slate-900">
          Screenshots ({screenshots.length})
        </h3>
        <div className="flex items-center gap-3">
          <p className="text-xs text-slate-500">PNG / JPEG, ≤ 5 MB. Resized to 1920px wide.</p>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/png,image/jpeg"
            className="hidden"
            onChange={pickFile}
            disabled={disabled || uploadMut.isPending}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled || uploadMut.isPending}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {uploadMut.isPending ? "Uploading…" : "Upload screenshot"}
          </button>
        </div>
      </div>

      {screenshots.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          No screenshots yet.
        </p>
      ) : (
        <DndContext
          sensors={sensors}
          collisionDetection={closestCenter}
          onDragEnd={onDragEnd}
        >
          <SortableContext
            items={screenshots.map((s) => s.id)}
            strategy={rectSortingStrategy}
          >
            <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {screenshots.map((s) => (
                <SortableThumb
                  key={s.id}
                  shot={s}
                  reportId={reportId}
                  findingId={findingId}
                  disabled={disabled}
                  onCaptionChange={(caption) => captionMut.mutate({ id: s.id, caption })}
                  onDelete={() => setDeleteTarget(s.id)}
                />
              ))}
            </ul>
          </SortableContext>
        </DndContext>
      )}

      <DeleteModal
        isOpen={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        onConfirm={async () => {
          if (deleteTarget) await deleteMut.mutateAsync(deleteTarget);
        }}
        title="Delete screenshot"
        message="Delete this screenshot? This action cannot be undone."
        successMessage="Screenshot deleted successfully."
      />
    </section>
  );
}

function SortableThumb({
  shot,
  reportId,
  findingId,
  disabled,
  onCaptionChange,
  onDelete,
}: {
  shot: FindingScreenshotRecord;
  reportId: number;
  findingId: number;
  disabled: boolean;
  onCaptionChange: (caption: string) => void;
  onDelete: () => void;
}) {
  const sortable = useSortable({ id: shot.id, disabled });
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = sortable;
  const { notify } = useNotification();
  const [caption, setCaption] = useState(shot.caption);
  const [isGenerating, setIsGenerating] = useState(false);
  const [showOverwriteConfirm, setShowOverwriteConfirm] = useState(false);

  async function handleGenerateCaption() {
    if (caption.trim() && !showOverwriteConfirm) {
      setShowOverwriteConfirm(true);
      return;
    }
    setShowOverwriteConfirm(false);

    if (!shot.image_url) {
      notify({ type: "error", message: "Screenshot image is not available." });
      return;
    }

    setIsGenerating(true);
    try {
      const res = await fetch(shot.image_url);
      if (!res.ok) {
        throw new Error("Failed to load screenshot image.");
      }
      const blob = await res.blob();
      const result = await generateImageCaption(blob, {
        reportId,
        findingId,
        screenshotId: shot.id,
      });

      setCaption(result.caption);
      onCaptionChange(result.caption);
      notify({ type: "success", message: "AI caption generated successfully." });
    } catch (err) {
      notify({ type: "error", message: formatCaptionErrorMessage(err) });
    } finally {
      setIsGenerating(false);
    }
  }

  return (
    <li
      ref={setNodeRef}
      style={{
        transform: CSS.Transform.toString(transform),
        transition,
        opacity: isDragging ? 0.5 : 1,
      }}
      className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm"
    >
      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>#{shot.order}</span>
        <button
          type="button"
          {...attributes}
          {...listeners}
          disabled={disabled}
          className="cursor-grab rounded px-2 py-0.5 hover:bg-slate-100 active:cursor-grabbing disabled:opacity-50"
          aria-label="Drag to reorder"
        >
          ⋮⋮
        </button>
      </div>
      {shot.image_url && (
        <a href={shot.image_url} target="_blank" rel="noreferrer">
          <img
            src={shot.image_url}
            alt={shot.caption || `screenshot ${shot.order}`}
            className="mt-2 max-h-64 w-full rounded-md border border-slate-200 object-contain"
          />
        </a>
      )}

      <textarea
        rows={3}
        value={caption}
        onChange={(e) => setCaption(e.target.value)}
        onBlur={() => caption !== shot.caption && onCaptionChange(caption)}
        placeholder="Evidence caption (concise, factual)..."
        maxLength={300}
        disabled={disabled}
        className="mt-3 w-full resize-none rounded-md border border-slate-300 px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 disabled:opacity-50"
      />

      {showOverwriteConfirm && (
        <div className="mt-2 rounded-md border border-amber-200 bg-amber-50 p-2 text-xs text-amber-800">
          <p className="font-medium">Replace existing caption with AI-generated caption?</p>
          <div className="mt-1.5 flex items-center gap-2">
            <button
              type="button"
              onClick={handleGenerateCaption}
              className="rounded bg-amber-600 px-2 py-0.5 text-xs font-medium text-white hover:bg-amber-700"
            >
              Replace
            </button>
            <button
              type="button"
              onClick={() => setShowOverwriteConfirm(false)}
              className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="mt-2 flex items-center justify-between">
        <button
          type="button"
          onClick={handleGenerateCaption}
          disabled={disabled || isGenerating}
          className="inline-flex items-center gap-1.5 rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
          title="Generate concise AI evidence caption"
        >
          {isGenerating ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>Generating…</span>
            </>
          ) : (
            <>
              <Sparkles className="h-3.5 w-3.5 text-indigo-500" />
              <span>AI Generate Caption</span>
            </>
          )}
        </button>

        <button
          type="button"
          title="Delete screenshot"
          onClick={onDelete}
          disabled={disabled}
          className="text-slate-400 hover:text-rose-600 disabled:opacity-50"
        >
          <Trash2 className="h-4 w-4" />
        </button>
      </div>
    </li>
  );
}
