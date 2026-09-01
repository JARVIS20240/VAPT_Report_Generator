import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useNavigate, useOutletContext, useParams } from "react-router-dom";

import { FindingForm } from "@/components/FindingForm";
import { api } from "@/lib/api";
import {
  mapFindingDraftToFormValues,
  attachFindingScreenshots,
  type FindingDraft,
} from "@/lib/ai";
import { useNotification } from "@/lib/notifications";
import type { FindingRecord, FindingWritePayload, ReportRecord, SharedReportContextRecord } from "@/lib/types";

type ReportContext = { report: ReportRecord };

export default function FindingNewPage() {
  const { id } = useParams<{ id: string }>();
  const reportId = id!;
  const { report } = useOutletContext<ReportContext>();
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const { notify } = useNotification();

  const [isAttaching, setIsAttaching] = useState(false);

  const aiDraft = location.state?.aiDraft as FindingDraft | undefined;
  const aiScreenshots = (location.state?.aiScreenshots as File[] | undefined) || [];

  const initialValues = useMemo(
    () => (aiDraft ? mapFindingDraftToFormValues(aiDraft) : undefined),
    [aiDraft],
  );

  const { data: context } = useQuery({
    queryKey: ["report-context", reportId],
    queryFn: async () => {
      const { data } = await api.get<SharedReportContextRecord>(`/reports/${reportId}/context/`);
      return data;
    },
  });

  const createMut = useMutation({
    mutationFn: async (payload: FindingWritePayload) => {
      const { data } = await api.post<FindingRecord>(
        `/reports/${reportId}/findings/`,
        payload,
      );
      return data;
    },
  });

  const handleSubmit = async (payload: FindingWritePayload, screenshots?: File[]) => {
    if (isAttaching || createMut.isPending) return;

    try {
      const created = await createMut.mutateAsync(payload);

      // Attach evidence screenshots sequentially if present
      if (screenshots && screenshots.length > 0) {
        setIsAttaching(true);
        const { attachedCount, failedCount } = await attachFindingScreenshots(
          Number(reportId),
          created.id,
          screenshots,
        );

        if (failedCount > 0) {
          notify({
            type: "error",
            message: `Finding created, but ${failedCount} evidence screenshot${failedCount === 1 ? "" : "s"} could not be attached.`,
          });
        } else if (attachedCount > 0) {
          notify({
            type: "success",
            message: `Finding created with ${attachedCount} evidence screenshot${attachedCount === 1 ? "" : "s"}.`,
          });
        }
      }

      qc.invalidateQueries({ queryKey: ["findings", reportId] });
      navigate(`../${created.id}`, { relative: "path" });
    } finally {
      setIsAttaching(false);
    }
  };

  if (report.is_locked) {
    return (
      <section className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-800">
        This report is final and locked. Reopen it before adding findings.
      </section>
    );
  }

  return (
    <section className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-slate-900">New finding</h2>
        <Link to=".." relative="path" className="text-sm text-slate-600 hover:underline">
          Back to list
        </Link>
      </div>
      <FindingForm
        initial={initialValues}
        isAiDraft={Boolean(aiDraft)}
        aiScreenshots={aiScreenshots}
        submitting={createMut.isPending || isAttaching}
        error={createMut.error}
        submitLabel="Create finding"
        onSubmit={handleSubmit}
        vulnerableLocation={context?.vulnerable_location}
      />
    </section>
  );
}
