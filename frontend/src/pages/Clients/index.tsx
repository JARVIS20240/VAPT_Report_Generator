import { useState, useEffect, useMemo, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useBlocker, Link } from "react-router-dom";
import { AxiosError } from "axios";
import { Trash2, Building2, Pencil, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { DeleteModal } from "@/components/DeleteModal";
import { useNotification } from "@/lib/notifications";
import type { ClientRecord } from "@/lib/types";

async function listClients(): Promise<ClientRecord[]> {
  const { data } = await api.get<ClientRecord[]>("/clients");
  return data;
}

async function createClient(payload: {
  name: string;
  code: string;
  contact_email: string;
}): Promise<ClientRecord> {
  const { data } = await api.post<ClientRecord>("/clients", payload);
  return data;
}

async function patchClient(
  id: number,
  payload: Partial<{ name: string; code: string; contact_email: string }>
): Promise<ClientRecord> {
  const { data } = await api.patch<ClientRecord>(`/clients/${id}`, payload);
  return data;
}

export default function ClientsListPage() {
  const { user } = useAuth();
  const canManage = user?.role === "admin" || user?.role === "lead";
  const qc = useQueryClient();
  const { notify } = useNotification();

  const [editingClient, setEditingClient] = useState<ClientRecord | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [isManualRefreshing, setIsManualRefreshing] = useState(false);

  // Form fields state
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const {
    data: clients = [],
    isLoading,
    isFetching,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["clients"],
    queryFn: listClients,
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
    mutationFn: createClient,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["clients"] });
      notify({ type: "success", message: "Client created successfully." });
      resetForm();
    },
  });

  const updateMut = useMutation({
    mutationFn: ({ id, ...patch }: { id: number; name: string; code: string; contact_email: string }) =>
      patchClient(id, patch),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["clients"] });
      notify({ type: "success", message: `Client ${updated.name} updated successfully.` });
      resetForm();
    },
  });

  const deleteMut = useMutation({
    mutationFn: async (id: number) => {
      await api.delete(`/clients/${id}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["clients"] });
      if (editingClient && deleteTarget === editingClient.id) {
        resetForm();
      }
    },
  });

  function resetForm() {
    setEditingClient(null);
    setName("");
    setCode("");
    setContactEmail("");
  }

  function handleSelectClientForEdit(client: ClientRecord) {
    if (isDirty) {
      const confirmSwitch = window.confirm(
        "You have unsaved changes in the client form. Discard and edit this client?"
      );
      if (!confirmSwitch) return;
    }
    setEditingClient(client);
    setName(client.name);
    setCode(client.code);
    setContactEmail(client.contact_email || "");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // Calculate dirty state
  const isDirty = useMemo(() => {
    if (editingClient) {
      return (
        name !== editingClient.name ||
        code !== editingClient.code ||
        contactEmail !== (editingClient.contact_email || "")
      );
    }
    return Boolean(name.trim() || code.trim() || contactEmail.trim());
  }, [editingClient, name, code, contactEmail]);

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
    setIsSubmitting(true);
    try {
      if (editingClient) {
        await updateMut.mutateAsync({
          id: editingClient.id,
          name,
          code,
          contact_email: contactEmail,
        });
      } else {
        await createMut.mutateAsync({
          name,
          code,
          contact_email: contactEmail,
        });
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  const activeMutation = editingClient ? updateMut : createMut;
  const errMsg = (activeMutation.error as AxiosError<Record<string, string[]>>)?.response?.data;

  return (
    <main className="mx-auto max-w-5xl space-y-8 p-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Clients</h1>
          <p className="mt-1 text-sm text-slate-500">
            Manage client organizations, assigned codes, and contact records.
          </p>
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

      {/* Top Card: Create / Edit Client */}
      {canManage && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs transition-all">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              {editingClient ? (
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                  <Pencil className="h-5 w-5" />
                </div>
              ) : (
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                  <Building2 className="h-5 w-5" />
                </div>
              )}
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  {editingClient ? `Edit Client: ${editingClient.name}` : "Create Client"}
                </h2>
                {editingClient && (
                  <p className="text-xs text-slate-500">
                    Update client information, company code, or primary contact.
                  </p>
                )}
              </div>
            </div>
            {editingClient && (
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

          <form onSubmit={handleFormSubmit} className="mt-5 grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Name <span className="text-rose-500">*</span>
              </label>
              <input
                required
                placeholder="Name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Code (e.g. ACME) <span className="text-rose-500">*</span>
              </label>
              <input
                required
                placeholder="Code (e.g. ACME)"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Contact Email
              </label>
              <input
                type="email"
                placeholder="contact@example.com"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
              />
            </div>

            {errMsg && (
              <div className="sm:col-span-3 rounded-md bg-rose-50 p-3 text-xs text-rose-700 border border-rose-200">
                {Object.entries(errMsg)
                  .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
                  .join(" • ")}
              </div>
            )}

            <div className="sm:col-span-3 flex items-center justify-end gap-3 pt-2">
              {editingClient && (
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
                  : editingClient
                  ? "Save Changes"
                  : "Create Client"}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Clients Table */}
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-200 bg-slate-50/50 px-6 py-4 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">All Registered Clients</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Click on a client or edit action to view or modify details.
            </p>
          </div>
          <span className="text-xs font-medium text-slate-500 bg-slate-200/60 px-2.5 py-1 rounded-full">
            {clients.length} {clients.length === 1 ? "client" : "clients"}
          </span>
        </div>

        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500 bg-slate-50/30">
            <tr>
              <th className="px-6 py-3 font-medium">Name</th>
              <th className="px-6 py-3 font-medium">Code</th>
              <th className="px-6 py-3 font-medium">Contact</th>
              <th className="px-6 py-3 font-medium">Projects</th>
              {canManage && <th className="px-6 py-3 font-medium text-right">Actions</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading || isManualRefreshing ? (
              Array.from({ length: 4 }).map((_, idx) => (
                <tr key={idx} className="animate-pulse">
                  <td className="px-6 py-4"><div className="h-4 w-32 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-16 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-40 rounded-sm bg-slate-200" /></td>
                  <td className="px-6 py-4"><div className="h-4 w-12 rounded-sm bg-slate-200" /></td>
                  {canManage && <td className="px-6 py-4 text-right"><div className="ml-auto h-4 w-16 rounded-sm bg-slate-200" /></td>}
                </tr>
              ))
            ) : isError ? (
              <tr>
                <td colSpan={canManage ? 5 : 4} className="px-6 py-8 text-center text-rose-600">
                  Failed to load clients.
                </td>
              </tr>
            ) : clients.length === 0 ? (
              <tr>
                <td colSpan={canManage ? 5 : 4} className="px-6 py-8 text-center text-slate-500">
                  No clients found.
                </td>
              </tr>
            ) : (
              clients.map((c) => {
                const isCurrentlyEditing = editingClient?.id === c.id;

                return (
                  <tr
                    key={c.id}
                    className={`transition-colors ${
                      isCurrentlyEditing
                        ? "bg-indigo-50/60 font-medium"
                        : "hover:bg-slate-50/60"
                    }`}
                  >
                    <td className="px-6 py-3.5 font-medium text-slate-900">
                      <div className="flex items-center gap-2">
                        <Link
                          to={`/clients/${c.id}`}
                          className="hover:text-indigo-600 hover:underline transition-colors"
                        >
                          {c.name}
                        </Link>
                      </div>
                    </td>
                    <td className="px-6 py-3.5 text-slate-700 font-mono text-xs">{c.code}</td>
                    <td className="px-6 py-3.5 text-slate-700">{c.contact_email || "—"}</td>
                    <td className="px-6 py-3.5 text-slate-700">
                      <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                        {c.project_count} {c.project_count === 1 ? "project" : "projects"}
                      </span>
                    </td>
                    {canManage && (
                      <td className="px-6 py-3.5 text-right">
                        <div className="flex items-center justify-end gap-3">
                          <button
                            type="button"
                            onClick={() => handleSelectClientForEdit(c)}
                            className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-indigo-600 transition-colors"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                            Edit
                          </button>
                          <button
                            type="button"
                            title="Delete client"
                            onClick={() => setDeleteTarget(c.id)}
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
        title="Delete client"
        message="Delete this client and all related projects/reports? This action cannot be undone."
        requireTyping="DELETE"
        successMessage="Client deleted successfully."
      />

      {/* Unsaved Changes Blocker Modal */}
      {blocker.state === "blocked" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">Unsaved Changes</h3>
            <p className="mt-2 text-sm text-slate-600">
              You have unsaved changes in the client form. Leave without saving?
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
