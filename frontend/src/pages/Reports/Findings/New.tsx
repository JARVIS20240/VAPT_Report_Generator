import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useOutletContext, useParams } from "react-router-dom";

import { FindingForm } from "@/components/FindingForm";
import { api } from "@/lib/api";
import type { FindingRecord, FindingWritePayload, ReportRecord, SharedReportContextRecord } from "@/lib/types";

type ReportContext = { report: ReportRecord };

export default function FindingNewPage() {
  const { id } = useParams<{ id: string }>();
  const reportId = id!;
  const { report } = useOutletContext<ReportContext>();
  const navigate = useNavigate();
  const qc = useQueryClient();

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
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["findings", reportId] });
      navigate(`../${created.id}`, { relative: "path" });
    },
  });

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
        submitting={createMut.isPending}
        error={createMut.error}
        submitLabel="Create finding"
        onSubmit={(payload) => createMut.mutateAsync(payload)}
        vulnerableLocation={context?.vulnerable_location}
      />
    </section>
  );
}
