import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { Link, useParams } from "react-router-dom";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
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

export default function ClientDetailPage() {
  const { id } = useParams<{ id: string }>();
  const clientId = id!;
  const { user } = useAuth();
  const canCreate = user?.role === "admin" || user?.role === "lead";

  const qc = useQueryClient();
  const { data: client } = useQuery({
    queryKey: ["client", clientId],
    queryFn: () => fetchClient(clientId),
  });
  const { data: projects = [], isLoading } = useQuery({
    queryKey: ["projects", { client: clientId }],
    queryFn: () => listProjects(clientId),
  });

  const createMut = useMutation({
    mutationFn: createProject,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects", { client: clientId }] }),
  });

  return (
    <main className="mx-auto max-w-5xl space-y-8 p-6">
      <nav className="text-sm text-slate-500">
        <Link to="/clients" className="hover:text-slate-900">Clients</Link>
        <span className="mx-2">/</span>
        <span className="text-slate-900">{client?.name ?? "…"}</span>
      </nav>

      <header>
        <h1 className="text-2xl font-semibold text-slate-900">
          {client?.name ?? "Loading…"}
        </h1>
        {client && (
          <p className="text-sm text-slate-500">
            {client.code} {client.contact_email && `• ${client.contact_email}`}
          </p>
        )}
      </header>

      {canCreate && client && (
        <CreateProjectCard
          clientId={client.id}
          loading={createMut.isPending}
          error={createMut.error}
          onSubmit={(p) => createMut.mutateAsync(p)}
        />
      )}

      <section className="rounded-2xl border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">Project</th>
              <th className="px-4 py-3 font-medium">Lead</th>
              <th className="px-4 py-3 font-medium">Members</th>
              <th className="px-4 py-3 font-medium">Window</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-slate-500">Loading…</td>
              </tr>
            )}
            {!isLoading && projects.length === 0 && (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-slate-500">No projects yet.</td>
              </tr>
            )}
            {projects.map((p) => (
              <tr key={p.id} className="border-b border-slate-100 last:border-0">
                <td className="px-4 py-3 font-medium text-slate-900">
                  <Link to={`/projects/${p.id}`} className="hover:underline">
                    {p.name}
                  </Link>
                </td>
                <td className="px-4 py-3 text-slate-700">{p.lead?.email ?? "—"}</td>
                <td className="px-4 py-3 text-slate-700">
                  {p.members.length === 0
                    ? "—"
                    : p.members.map((m: ProjectMember) => m.email).join(", ")}
                </td>
                <td className="px-4 py-3 text-slate-700">
                  {p.start_date ?? "—"} → {p.end_date ?? "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}

function CreateProjectCard({
  clientId,
  loading,
  error,
  onSubmit,
}: {
  clientId: number;
  loading: boolean;
  error: unknown;
  onSubmit: (payload: {
    client: number;
    name: string;
    scope: string;
    start_date?: string;
    end_date?: string;
    lead_id: number;
    member_ids: number[];
  }) => Promise<unknown>;
}) {
  const { data: users = [] } = useQuery({
    queryKey: ["users-lite"],
    queryFn: listUsers,
  });

  const [name, setName] = useState("");
  const [scope, setScope] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [leadId, setLeadId] = useState<number | "">("");
  const [memberIds, setMemberIds] = useState<number[]>([]);

  async function handle(e: FormEvent) {
    e.preventDefault();
    if (!leadId) return;
    await onSubmit({
      client: clientId,
      name,
      scope,
      start_date: start || undefined,
      end_date: end || undefined,
      lead_id: Number(leadId),
      member_ids: memberIds,
    });
    setName("");
    setScope("");
    setStart("");
    setEnd("");
    setLeadId("");
    setMemberIds([]);
  }

  const errMsg = (error as AxiosError<Record<string, string[] | string>>)?.response?.data;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6">
      <h2 className="text-base font-semibold text-slate-900">Create project</h2>
      <form onSubmit={handle} className="mt-4 grid grid-cols-2 gap-3">
        <input
          required
          placeholder="Project name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="col-span-2 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <textarea
          placeholder="Scope"
          value={scope}
          onChange={(e) => setScope(e.target.value)}
          className="col-span-2 min-h-[60px] rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          type="date"
          value={start}
          onChange={(e) => setStart(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          type="date"
          value={end}
          onChange={(e) => setEnd(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          required
          value={leadId}
          onChange={(e) => setLeadId(e.target.value ? Number(e.target.value) : "")}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">Lead…</option>
          {users.map((u) => (
            <option key={u.id} value={u.id}>{u.email}</option>
          ))}
        </select>
        <select
          multiple
          value={memberIds.map(String)}
          onChange={(e) =>
            setMemberIds(
              Array.from(e.target.selectedOptions).map((o) => Number(o.value))
            )
          }
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          {users.map((u) => (
            <option key={u.id} value={u.id}>{u.email}</option>
          ))}
        </select>
        {errMsg && (
          <p className="col-span-2 text-sm text-rose-600">
            {typeof errMsg === "string"
              ? errMsg
              : Object.entries(errMsg)
                  .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
                  .join(" • ")}
          </p>
        )}
        <button
          type="submit"
          disabled={loading}
          className="col-span-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {loading ? "Creating…" : "Create project"}
        </button>
      </form>
    </section>
  );
}
