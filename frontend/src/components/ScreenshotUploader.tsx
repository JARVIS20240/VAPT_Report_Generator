import { useRef, useState, type ChangeEvent } from "react";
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

import { api } from "@/lib/api";
import type { FindingScreenshotRecord } from "@/lib/types";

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
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
  );

  const findingKey = ["finding", reportId, findingId];

  const uploadMut = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append("image", file);
      const { data } = await api.post<FindingScreenshotRecord>(
        `/reports/${reportId}/findings/${findingId}/screenshots`,
        fd,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: findingKey }),
    onError: (e) => {
      const body = (e as AxiosError<{ image?: string; detail?: string }>).response?.data;
      setUploadError(body?.image ?? body?.detail ?? "Upload failed.");
    },
  });

  const captionMut = useMutation({
    mutationFn: async ({ id, caption }: { id: number; caption: string }) => {
      const { data } = await api.patch<FindingScreenshotRecord>(
        `/reports/${reportId}/findings/${findingId}/screenshots/${id}`,
        { caption },
      );
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: findingKey }),
  });

  const deleteMut = useMutation({
    mutationFn: async (id: number) => {
      await api.delete(
        `/reports/${reportId}/findings/${findingId}/screenshots/${id}`,
      );
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: findingKey }),
  });

  const reorderMut = useMutation({
    mutationFn: async (order: number[]) => {
      const { data } = await api.post<FindingScreenshotRecord[]>(
        `/reports/${reportId}/findings/${findingId}/screenshots/reorder`,
        { order },
      );
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: findingKey }),
  });

  function pickFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploadError(null);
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

      {uploadError && (
        <p className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700">{uploadError}</p>
      )}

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
                  disabled={disabled}
                  onCaptionChange={(caption) => captionMut.mutate({ id: s.id, caption })}
                  onDelete={() => deleteMut.mutate(s.id)}
                />
              ))}
            </ul>
          </SortableContext>
        </DndContext>
      )}
    </section>
  );
}

function SortableThumb({
  shot,
  disabled,
  onCaptionChange,
  onDelete,
}: {
  shot: FindingScreenshotRecord;
  disabled: boolean;
  onCaptionChange: (caption: string) => void;
  onDelete: () => void;
}) {
  const sortable = useSortable({ id: shot.id, disabled });
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = sortable;
  const [caption, setCaption] = useState(shot.caption);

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
      <input
        value={caption}
        onChange={(e) => setCaption(e.target.value)}
        onBlur={() => caption !== shot.caption && onCaptionChange(caption)}
        placeholder="Caption…"
        disabled={disabled}
        className="mt-3 w-full rounded-md border border-slate-300 px-2 py-1 text-sm"
      />
      <div className="mt-2 flex justify-end">
        <button
          type="button"
          onClick={onDelete}
          disabled={disabled}
          className="text-xs text-rose-600 hover:text-rose-800 disabled:opacity-50"
        >
          Delete
        </button>
      </div>
    </li>
  );
}
