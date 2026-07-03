import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useOutletContext, useParams } from "react-router-dom";
import { Trash2 } from "lucide-react";

import { DeleteModal } from "@/components/DeleteModal";
import { FindingForm } from "@/components/FindingForm";
import { ScreenshotUploader } from "@/components/ScreenshotUploader";
import { api } from "@/lib/api";
import type { FindingRecord, FindingWritePayload, ReportRecord, SharedReportContextRecord } from "@/lib/types";

type ReportContext = { report: ReportRecord };

export default function FindingEditorPage() {
  const { id, fid } = useParams<{ id: string; fid: string }>();
  const reportId = id!;
  const findingId = fid!;
  const { report } = useOutletContext<ReportContext>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [showDeleteModal, setShowDeleteModal] = useState(false);

  const findingKey = ["finding", Number(reportId), Number(findingId)];

  const { data: finding, isLoading } = useQuery({
    queryKey: findingKey,
    queryFn: async () => {
      const { data } = await api.get<FindingRecord>(
        `/reports/${reportId}/findings/${findingId}/`,
      );
      return data;
    },
  });

  const { data: context } = useQuery({
    queryKey: ["report-context", reportId],
    queryFn: async () => {
      const { data } = await api.get<SharedReportContextRecord>(`/reports/${reportId}/context/`);
      return data;
    },
  });

  const updateMut = useMutation({
    mutationFn: async (payload: FindingWritePayload) => {
      const { data } = await api.patch<FindingRecord>(
        `/reports/${reportId}/findings/${findingId}/`,
        payload,
      );
      return data;
    },
    onSuccess: (updated) => {
      qc.setQueryData(findingKey, updated);
      qc.invalidateQueries({ queryKey: ["findings", reportId] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: async () => {
      await api.delete(`/reports/${reportId}/findings/${findingId}/`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["findings", reportId] });
      navigate("..", { relative: "path" });
    },
  });

  if (isLoading || !finding) {
    return <p className="text-sm text-slate-500">Loading finding…</p>;
  }

  const locked = report.is_locked;

  return (
    <section className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs font-mono text-slate-500">Finding #{finding.serial_no}</p>
          <h2 className="text-lg font-semibold text-slate-900">
            {finding.name || "Untitled finding"}
          </h2>
        </div>
        <div className="flex items-center gap-3">
          <Link to=".." relative="path" className="text-sm text-slate-600 hover:underline">
            Back to list
          </Link>
          {!locked && (
            <button
              type="button"
              title="Delete finding"
              onClick={() => setShowDeleteModal(true)}
              disabled={deleteMut.isPending}
              className="text-slate-400 hover:text-rose-600 disabled:opacity-50"
            >
              <Trash2 className="h-5 w-5" />
            </button>
          )}
        </div>
      </div>

      {locked && (
        <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Report is final — finding is read-only. Reopen the report to edit.
        </p>
      )}

      <FindingForm
        initial={finding}
        submitting={updateMut.isPending}
        error={updateMut.error}
        disabled={locked}
        submitLabel="Save changes"
        onSubmit={(payload) => updateMut.mutateAsync(payload)}
        vulnerableLocation={context?.vulnerable_location}
      />

      <ScreenshotUploader
        reportId={Number(reportId)}
        findingId={Number(findingId)}
        screenshots={finding.screenshots}
        disabled={locked}
      />

      <DeleteModal
        isOpen={showDeleteModal}
        onClose={() => setShowDeleteModal(false)}
        onConfirm={async () => {
          await deleteMut.mutateAsync();
        }}
        title="Delete finding"
        message="Delete this finding and its screenshots? This action cannot be undone."
        requireTyping="DELETE"
        successMessage="Finding deleted successfully."
      />
    </section>
  );
}
