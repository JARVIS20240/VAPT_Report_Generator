import { useState, useEffect, useMemo, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useBlocker, Link, useParams } from "react-router-dom";
import { AxiosError } from "axios";
import { FolderKanban, Pencil, Trash2, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { DeleteModal } from "@/components/DeleteModal";
import { MultiSelect } from "@/components/MultiSelect";
import { useNotification } from "@/lib/notifications";
import type { ClientRecord, ProjectMember, ProjectRecord } from "@/lib/types";

interface UserLite {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
}

async function fetchClient(id: string): Promise<ClientRecord> {
  const { data } = await api.get<ClientRecord>(`/clients/${id}`);
  return data;
}

async function listProjects(clientId: string): Promise<ProjectRecord[]> {
  const { data } = await api.get<ProjectRecord[]>("/projects", {
    params: { client: clientId },
  });
  return data;
}

async function listUsers(): Promise<UserLite[]> {
  const { data } = await api.get<UserLite[]>("/users");
  return data;
}

async function createProject(payload: {
  client: number;
  name: string;
  scope: string;
  start_date?: string;
  end_date?: string;
  lead_id: number;
  member_ids: number[];
}): Promise<ProjectRecord> {
  const { data } = await api.post<ProjectRecord>("/projects", payload);
  return data;
}

async function patchProject(
  id: number,
  payload: Partial<{
    name: string;
    scope: string;
    start_date: string;
    end_date: string;
    lead_id: number;
    member_ids: number[];
  }>
): Promise<ProjectRecord> {
  const { data } = await api.patch<ProjectRecord>(`/projects/${id}`, payload);
  return data;
}

export default function ClientDetailPage() {
  const { id } = useParams<{ id: string }>();
  const clientId = id!;
  const { user } = useAuth();
  const canManage = user?.role === "admin" || user?.role === "lead";

  const qc = useQueryClient();
  const { notify } = useNotification();

  const [editingProject, setEditingProject] = useState<ProjectRecord | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [isManualRefreshing, setIsManualRefreshing] = useState(false);

  // Form fields state
  const [name, setName] = useState("");
  const [scope, setScope] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [leadId, setLeadId] = useState<number | "">("");
  const [memberIds, setMemberIds] = useState<number[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { data: client } = useQuery({
    queryKey: ["client", clientId],
    queryFn: () => fetchClient(clientId),
  });

  const {
    data: projects = [],
    isLoading,
    isFetching,
    refetch,
  } = useQuery({
    queryKey: ["projects", { client: clientId }],
    queryFn: () => listProjects(clientId),
  });

  const { data: users = [] } = useQuery({
    queryKey: ["users-lite"],
    queryFn: listUsers,
  });

  const handleRefresh = async () => {
    setIsManualRefreshing(true);
    try {
      await Promise.all([
        refetch(),
        new Promise((resolve) => setTimeout(resolve, 600)),
      ]);
    } finally {
      setIsManualRefreshing(false);
    }
  };

  const createMut = useMutation({
    mutationFn: createProject,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects", { client: clientId }] });
      notify({ type: "success", message: "Project created successfully." });
      resetForm();
    },
  });

  const updateMut = useMutation({
    mutationFn: ({ id, ...patch }: { id: number; name: string; scope: string; start_date?: string; end_date?: string; lead_id: number; member_ids: number[] }) =>
      patchProject(id, patch),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["projects", { client: clientId }] });
      notify({ type: "success", message: `Project ${updated.name} updated successfully.` });
      resetForm();
    },
  });

  const deleteMut = useMutation({
    mutationFn: async (projectId: number) => {
      await api.delete(`/projects/${projectId}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects", { client: clientId }] });
      if (editingProject && deleteTarget === editingProject.id) {
        resetForm();
      }
    },
  });

  function resetForm() {
    setEditingProject(null);
    setName("");
    setScope("");
    setStart("");
    setEnd("");
    setLeadId("");
    setMemberIds([]);
  }

  function handleSelectProjectForEdit(p: ProjectRecord) {
    if (isDirty) {
      const confirmSwitch = window.confirm(
        "You have unsaved changes in the project form. Discard and edit this project?"
      );
      if (!confirmSwitch) return;
    }
    setEditingProject(p);
    setName(p.name);
    setScope(p.scope || "");
    setStart(p.start_date || "");
    setEnd(p.end_date || "");
    setLeadId(p.lead?.id || "");
    setMemberIds(p.members.map((m) => m.id));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // Calculate dirty state
  const isDirty = useMemo(() => {
    if (editingProject) {
      const origMembers = editingProject.members.map((m) => m.id).sort();
      const currMembers = [...memberIds].sort();
      const membersChanged = JSON.stringify(origMembers) !== JSON.stringify(currMembers);

      return (
        name !== editingProject.name ||
        scope !== (editingProject.scope || "") ||
        start !== (editingProject.start_date || "") ||
        end !== (editingProject.end_date || "") ||
        Number(leadId) !== (editingProject.lead?.id || 0) ||
        membersChanged
      );
    }
    return Boolean(
      name.trim() ||
      scope.trim() ||
      start ||
      end ||
      leadId !== "" ||
      memberIds.length > 0
    );
  }, [editingProject, name, scope, start, end, leadId, memberIds]);

  // Browser refresh/close alert
  useEffect(() => {
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      if (isDirty && !isSubmitting) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [isDirty, isSubmitting]);

  // Route change blocker
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isDirty && !isSubmitting && currentLocation.pathname !== nextLocation.pathname
  );

  async function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    if (!leadId) return;
    setIsSubmitting(true);
    try {
      if (editingProject) {
        await updateMut.mutateAsync({
          id: editingProject.id,
          name,
          scope,
          start_date: start || undefined,
          end_date: end || undefined,
          lead_id: Number(leadId),
          member_ids: memberIds,
        });
      } else {
        await createMut.mutateAsync({
          client: Number(clientId),
          name,
          scope,
          start_date: start || undefined,
          end_date: end || undefined,
          lead_id: Number(leadId),
          member_ids: memberIds,
        });
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  const activeMutation = editingProject ? updateMut : createMut;
  const errMsg = (activeMutation.error as AxiosError<Record<string, string[] | string>>)?.response?.data;

  return (
    <main className="mx-auto max-w-5xl space-y-8 p-6">
      <nav className="text-sm text-slate-500">
        <Link to="/clients" className="hover:text-slate-900">Clients</Link>
        <span className="mx-2">/</span>
        <span className="text-slate-900">{client?.name ?? "…"}</span>
      </nav>

      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            {client?.name ?? "Client Details"}
          </h1>
          {client && (
            <p className="mt-1 text-sm text-slate-500">
              Code: <span className="font-mono text-xs">{client.code}</span> {client.contact_email && `• Contact: ${client.contact_email}`}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={handleRefresh}
          disabled={isFetching || isManualRefreshing}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shadow-2xs disabled:opacity-60 cursor-pointer"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 text-slate-500 ${
              isFetching || isManualRefreshing ? "animate-spin" : ""
            }`}
          />
          Refresh
        </button>
      </header>

      {/* Top Card: Create / Edit Project */}
      {canManage && client && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs transition-all">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              {editingProject ? (
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                  <Pencil className="h-5 w-5" />
                </div>
              ) : (
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                  <FolderKanban className="h-5 w-5" />
                </div>
              )}
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  {editingProject ? `Edit Project: ${editingProject.name}` : "Create Project"}
                </h2>
                {editingProject && (
                  <p className="text-xs text-slate-500">
                    Update project scope, assessment dates, lead, or team members.
                  </p>
                )}
              </div>
            </div>
            {editingProject && (
              <button
                type="button"
                onClick={() => {
                  if (isDirty) {
                    const confirmCancel = window.confirm(
                      "You have unsaved changes. Discard and cancel editing?"
                    );
                    if (!confirmCancel) return;
                  }
                  resetForm();
                }}
                className="text-xs font-medium text-slate-500 hover:text-slate-800 transition-colors"
              >
                Cancel Edit
              </button>
            )}
          </div>

          <form onSubmit={handleFormSubmit} className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Project Name <span className="text-rose-500">*</span>
              </label>
              <input
                required
                placeholder="Project name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium text-slate-700">Scope</label>
              <textarea
                placeholder="Target URLs, IP ranges, or applications in scope"
                value={scope}
                onChange={(e) => setScope(e.target.value)}
                className="w-full min-h-[60px] rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Start Date</label>
              <input
                type="date"
                value={start}
                onChange={(e) => setStart(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">End Date</label>
              <input
                type="date"
                value={end}
                onChange={(e) => setEnd(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Team Lead <span className="text-rose-500">*</span>
              </label>
              <select
                required
                value={leadId}
                onChange={(e) => setLeadId(e.target.value ? Number(e.target.value) : "")}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
              >
                <option value="">Select lead…</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.first_name || u.last_name ? `${u.first_name} ${u.last_name} (${u.email})` : u.email}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Project Members
              </label>
              <MultiSelect
                options={users.map((u) => ({
                  value: u.id,
                  label: u.first_name || u.last_name ? `${u.first_name} ${u.last_name}`.trim() : u.email,
                  subLabel: u.email,
                }))}
                selectedValues={memberIds}
                onChange={(vals) => setMemberIds(vals.map(Number))}
                placeholder="Select team members…"
              />
            </div>

            {errMsg && (
              <div className="sm:col-span-2 rounded-md bg-rose-50 p-3 text-xs text-rose-700 border border-rose-200">
                {Object.entries(errMsg)
                  .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
                  .join(" • ")}
              </div>
            )}

            <div className="sm:col-span-2 flex items-center justify-end gap-3 pt-2">
              {editingProject && (
                <button
                  type="button"
                  onClick={() => {
                    if (isDirty) {
                      const confirmCancel = window.confirm(
                        "You have unsaved changes. Discard and cancel editing?"
                      );
                      if (!confirmCancel) return;
                    }
                    resetForm();
                  }}
                  className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 transition-colors"
                >
                  Cancel
                </button>
              )}
              <button
                type="submit"
                disabled={activeMutation.isPending}
                className="rounded-md bg-slate-900 px-5 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50 transition-colors shadow-2xs"
              >
                {activeMutation.isPending
                  ? "Saving…"
                  : editingProject
                  ? "Save Changes"
                  : "Create Project"}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Projects Table */}
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-200 bg-slate-50/50 px-6 py-4 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Projects under {client?.name ?? "Client"}</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Click on a project name or edit button to manage reports and scope.
            </p>
          </div>
          <span className="text-xs font-medium text-slate-500 bg-slate-200/60 px-2.5 py-1 rounded-full">
            {projects.length} {projects.length === 1 ? "project" : "projects"}
          </span>
        </div>

        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500 bg-slate-50/30">
            <tr>
              <th className="px-6 py-3 font-medium">Project</th>
              <th className="px-6 py-3 font-medium">Lead</th>
              <th className="px-6 py-3 font-medium">Members</th>
              <th className="px-6 py-3 font-medium">Window</th>
              {canManage && <th className="px-6 py-3 font-medium text-right">Actions</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading || isManualRefreshing ? (
              Array.from({ length: 3 }).map((_, idx) => (
                <tr key={idx} className="animate-pulse">
                  <td className="px-6 py-4"><div className="h-4 w-36 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-28 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-32 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-24 rounded-sm bg-slate-200" /></td>
                  {canManage && <td className="px-6 py-4 text-right"><div className="ml-auto h-4 w-16 rounded-sm bg-slate-200" /></td>}
                </tr>
              ))
            ) : projects.length === 0 ? (
              <tr>
                <td colSpan={canManage ? 5 : 4} className="px-6 py-8 text-center text-slate-500">
                  No projects yet.
                </td>
              </tr>
            ) : (
              projects.map((p) => {
                const isCurrentlyEditing = editingProject?.id === p.id;

                return (
                  <tr
                    key={p.id}
                    className={`transition-colors ${
                      isCurrentlyEditing
                        ? "bg-indigo-50/60 font-medium"
                        : "hover:bg-slate-50/60"
                    }`}
                  >
                    <td className="px-6 py-3.5 font-medium text-slate-900">
                      <Link to={`/projects/${p.id}`} className="hover:text-indigo-600 hover:underline transition-colors">
                        {p.name}
                      </Link>
                    </td>
                    <td className="px-6 py-3.5 text-slate-700">{p.lead?.email ?? "—"}</td>
                    <td className="px-6 py-3.5 text-slate-700">
                      {p.members.length === 0
                        ? "—"
                        : p.members.map((m: ProjectMember) => m.email).join(", ")}
                    </td>
                    <td className="px-6 py-3.5 text-slate-700 font-mono text-xs">
                      {p.start_date ?? "—"} → {p.end_date ?? "—"}
                    </td>
                    {canManage && (
                      <td className="px-6 py-3.5 text-right">
                        <div className="flex items-center justify-end gap-3">
                          <button
                            type="button"
                            onClick={() => handleSelectProjectForEdit(p)}
                            className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-indigo-600 transition-colors"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                            Edit
                          </button>
                          <button
                            type="button"
                            title="Delete project"
                            onClick={() => setDeleteTarget(p.id)}
                            className="inline-flex items-center gap-1 text-xs font-medium text-rose-600 hover:text-rose-800 transition-colors"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </section>

      <DeleteModal
        isOpen={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        onConfirm={async () => {
          if (deleteTarget) await deleteMut.mutateAsync(deleteTarget);
        }}
        title="Delete project"
        message="Delete this project and all related reports and findings? This action cannot be undone."
        requireTyping="DELETE"
        successMessage="Project deleted successfully."
      />

      {/* Unsaved Changes Blocker Modal */}
      {blocker.state === "blocked" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">Unsaved Changes</h3>
            <p className="mt-2 text-sm text-slate-600">
              You have unsaved changes in the project form. Leave without saving?
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => blocker.reset()}
                className="rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Stay on page
              </button>
              <button
                type="button"
                onClick={() => blocker.proceed()}
                className="rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800"
              >
                Leave without saving
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
