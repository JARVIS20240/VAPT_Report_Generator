import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useOutletContext, useParams } from "react-router-dom";
import { Sparkles } from "lucide-react";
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
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";

import { SeverityBadge } from "@/components/SeverityBadge";
import { AIFindingWizard } from "@/components/AIFindingWizard";
import { api } from "@/lib/api";
import type { FindingRecord, ReportRecord } from "@/lib/types";

type ReportContext = { report: ReportRecord };

async function fetchFindings(reportId: string) {
  const { data } = await api.get<FindingRecord[]>(`/reports/${reportId}/findings/`);
  return data;
}

export default function FindingsListPage() {
  const { id } = useParams<{ id: string }>();
  const reportId = id!;
  const { report } = useOutletContext<ReportContext>();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: findings = [], isLoading } = useQuery({
    queryKey: ["findings", reportId],
    queryFn: () => fetchFindings(reportId),
  });

  const reorderMut = useMutation({
    mutationFn: async (order: number[]) => {
      const { data } = await api.post<FindingRecord[]>(
        `/reports/${reportId}/findings/reorder/`,
        { order },
      );
      return data;
    },
    onMutate: async (order) => {
      await qc.cancelQueries({ queryKey: ["findings", reportId] });
      const previous = qc.getQueryData<FindingRecord[]>(["findings", reportId]);
      if (previous) {
        const byId = new Map(previous.map((f) => [f.id, f]));
        const reordered = order
          .map((fid, idx) => {
            const f = byId.get(fid);
            return f ? { ...f, serial_no: idx + 1 } : null;
          })
          .filter((f): f is FindingRecord => f !== null);
        qc.setQueryData(["findings", reportId], reordered);
      }
      return { previous };
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.previous) qc.setQueryData(["findings", reportId], ctx.previous);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ["findings", reportId] }),
  });

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
  );

  const ids = useMemo(() => findings.map((f) => f.id), [findings]);

  function onDragEnd(e: DragEndEvent) {
    const { active, over } = e;
    if (!over || active.id === over.id) return;
    const oldIdx = ids.indexOf(Number(active.id));
    const newIdx = ids.indexOf(Number(over.id));
    if (oldIdx < 0 || newIdx < 0) return;
    reorderMut.mutate(arrayMove(ids, oldIdx, newIdx));
  }

  const locked = report.is_locked;
  const [wizardOpen, setWizardOpen] = useState(false);

  return (
    <section className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-500">
          {findings.length === 0
            ? "No findings yet."
            : `${findings.length} finding${findings.length === 1 ? "" : "s"} — drag to reorder.`}
        </p>
        {!locked && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setWizardOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-md border border-purple-300 bg-purple-50 px-3 py-2 text-sm font-medium text-purple-700 hover:bg-purple-100 transition-colors shadow-2xs cursor-pointer"
            >
              <Sparkles className="h-4 w-4 text-purple-600" />
              <span>AI Finding Wizard</span>
            </button>
            <Link
              to="new"
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              New finding
            </Link>
          </div>
        )}
      </div>

      <AIFindingWizard
        reportId={Number(reportId)}
        isOpen={wizardOpen}
        onClose={() => setWizardOpen(false)}
        onUseDraft={(draft, screenshots) => {
          setWizardOpen(false);
          navigate("new", { state: { aiDraft: draft, aiScreenshots: screenshots } });
        }}
      />

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading…</p>
      ) : (
        <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
          <SortableContext items={ids} strategy={verticalListSortingStrategy}>
            <ul className="divide-y divide-slate-200 overflow-hidden rounded-2xl border border-slate-200 bg-white">
              {findings.map((f) => (
                <SortableRow key={f.id} finding={f} disabled={locked} />
              ))}
              {findings.length === 0 && !locked && (
                <li className="p-8 text-center text-sm text-slate-500">
                  Click <strong>New finding</strong> to add the first one.
                </li>
              )}
            </ul>
          </SortableContext>
        </DndContext>
      )}
    </section>
  );
}

function SortableRow({
  finding,
  disabled,
}: {
  finding: FindingRecord;
  disabled: boolean;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: finding.id,
    disabled,
  });
  return (
    <li
      ref={setNodeRef}
      style={{
        transform: CSS.Transform.toString(transform),
        transition,
        opacity: isDragging ? 0.5 : 1,
      }}
      className="flex items-center gap-3 px-4 py-3"
    >
      <button
        type="button"
        {...attributes}
        {...listeners}
        disabled={disabled}
        className="cursor-grab rounded px-1 text-slate-400 hover:bg-slate-100 active:cursor-grabbing disabled:opacity-50"
        aria-label="Drag to reorder"
      >
        ⋮⋮
      </button>
      <span className="w-8 shrink-0 text-xs font-mono text-slate-500">#{finding.serial_no}</span>
      <Link to={String(finding.id)} className="flex-1 text-sm font-medium text-slate-900 hover:underline">
        {finding.name || <span className="italic text-slate-400">untitled</span>}
      </Link>
      <SeverityBadge
        severity={finding.severity}
        overridden={Boolean(finding.severity_override)}
      />
      <span className="w-24 text-right text-xs text-slate-500">
        {finding.screenshots.length} shot
        {finding.screenshots.length === 1 ? "" : "s"}
      </span>
    </li>
  );
}
