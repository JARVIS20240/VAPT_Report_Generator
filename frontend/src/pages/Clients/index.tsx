import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { Link } from "react-router-dom";
import { Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { DeleteModal } from "@/components/DeleteModal";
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

export default function ClientsListPage() {
  const { user } = useAuth();
  const canCreate = user?.role === "admin" || user?.role === "lead";
  const qc = useQueryClient();
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);

  const { data: clients = [], isPending, isError } = useQuery({
    queryKey: ["clients"],
    queryFn: listClients,
  });

  const createMut = useMutation({
    mutationFn: createClient,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["clients"] }),
  });

  const deleteMut = useMutation({
    mutationFn: async (id: number) => {
      await api.delete(`/clients/${id}`);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["clients"] }),
  });

  return (
    <main className="mx-auto max-w-5xl space-y-8 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-slate-900">Clients</h1>
      </header>

      {canCreate && (
        <CreateClientCard
          loading={createMut.isPending}
          error={createMut.error}
          onSubmit={(p) => createMut.mutateAsync(p)}
        />
      )}

      <section className="rounded-2xl border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">Name</th>
              <th className="px-4 py-3 font-medium">Code</th>
              <th className="px-4 py-3 font-medium">Contact</th>
              <th className="px-4 py-3 font-medium">Projects</th>
              {canCreate && <th className="px-4 py-3 font-medium text-right">Actions</th>}
            </tr>
          </thead>
          <tbody>
            {isPending && (
              <tr>
                <td colSpan={canCreate ? 5 : 4} className="px-4 py-6 text-slate-500">
                  Loading…
                </td>
              </tr>
            )}
            {isError && (
              <tr>
                <td colSpan={canCreate ? 5 : 4} className="px-4 py-6 text-rose-600">
                  Failed to load clients.
                </td>
              </tr>
            )}
            {!isPending && !isError && clients.length === 0 && (
              <tr>
                <td colSpan={canCreate ? 5 : 4} className="px-4 py-6 text-slate-500">
                  No clients yet.
                </td>
              </tr>
            )}
            {clients.map((c) => (
              <tr key={c.id} className="border-b border-slate-100 last:border-0">
                <td className="px-4 py-3 font-medium text-slate-900">
                  <Link
                    to={`/clients/${c.id}`}
                    className="hover:underline"
                  >
                    {c.name}
                  </Link>
                </td>
                <td className="px-4 py-3 text-slate-700">{c.code}</td>
                <td className="px-4 py-3 text-slate-700">{c.contact_email || "—"}</td>
                <td className="px-4 py-3 text-slate-700">{c.project_count}</td>
                {canCreate && (
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      title="Delete client"
                      onClick={() => setDeleteTarget(c.id)}
                      className="text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="h-4 w-4 inline-block" />
                    </button>
                  </td>
                )}
              </tr>
            ))}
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
    </main>
  );
}

function CreateClientCard({
  loading,
  error,
  onSubmit,
}: {
  loading: boolean;
  error: unknown;
  onSubmit: (p: { name: string; code: string; contact_email: string }) => Promise<unknown>;
}) {
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [email, setEmail] = useState("");

  async function handle(e: FormEvent) {
    e.preventDefault();
    await onSubmit({ name, code, contact_email: email });
    setName("");
    setCode("");
    setEmail("");
  }

  const errMsg = (error as AxiosError<Record<string, string[]>>)?.response?.data;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6">
      <h2 className="text-base font-semibold text-slate-900">Create client</h2>
      <form onSubmit={handle} className="mt-4 grid grid-cols-3 gap-3">
        <input
          required
          placeholder="Name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          required
          placeholder="Code (e.g. ACME)"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          type="email"
          placeholder="Contact email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        {errMsg && (
          <p className="col-span-3 text-sm text-rose-600">
            {Object.entries(errMsg)
              .map(([k, v]) => `${k}: ${(v as string[]).join(", ")}`)
              .join(" • ")}
          </p>
        )}
        <button
          type="submit"
          disabled={loading}
          className="col-span-3 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {loading ? "Creating…" : "Create client"}
        </button>
      </form>
    </section>
  );
}
