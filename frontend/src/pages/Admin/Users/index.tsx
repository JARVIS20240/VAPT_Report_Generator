import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AxiosError } from "axios";

import { api } from "@/lib/api";
import type { Role } from "@/lib/auth";

interface User {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  role: Role;
  is_active: boolean;
}

const ROLES: { value: Role; label: string }[] = [
  { value: "admin", label: "Admin" },
  { value: "lead", label: "Team Lead" },
  { value: "analyst", label: "Analyst" },
  { value: "viewer", label: "Viewer" },
];

async function listUsers(): Promise<User[]> {
  const { data } = await api.get<User[]>("/users");
  return data;
}

async function createUser(payload: {
  email: string;
  password: string;
  role: Role;
  first_name: string;
  last_name: string;
}): Promise<User> {
  const { data } = await api.post<User>("/users", payload);
  return data;
}

async function patchUser(id: number, payload: Partial<User>): Promise<User> {
  const { data } = await api.patch<User>(`/users/${id}`, payload);
  return data;
}

export default function AdminUsersPage() {
  const qc = useQueryClient();
  const { data: users = [], isLoading } = useQuery({
    queryKey: ["users"],
    queryFn: listUsers,
  });

  const createMut = useMutation({
    mutationFn: createUser,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });

  const updateMut = useMutation({
    mutationFn: ({ id, ...patch }: Partial<User> & { id: number }) =>
      patchUser(id, patch),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });

  return (
    <main className="mx-auto max-w-5xl space-y-8 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-slate-900">Users</h1>
      </header>

      <CreateUserCard
        loading={createMut.isPending}
        error={createMut.error}
        onSubmit={(payload) => createMut.mutateAsync(payload)}
      />

      <section className="rounded-2xl border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">Email</th>
              <th className="px-4 py-3 font-medium">Name</th>
              <th className="px-4 py-3 font-medium">Role</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium" />
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td className="px-4 py-6 text-slate-500" colSpan={5}>
                  Loading…
                </td>
              </tr>
            )}
            {users.map((u) => (
              <tr key={u.id} className="border-b border-slate-100 last:border-0">
                <td className="px-4 py-3 font-medium text-slate-900">{u.email}</td>
                <td className="px-4 py-3 text-slate-700">
                  {u.first_name} {u.last_name}
                </td>
                <td className="px-4 py-3">
                  <select
                    value={u.role}
                    onChange={(e) =>
                      updateMut.mutate({ id: u.id, role: e.target.value as Role })
                    }
                    className="rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
                  >
                    {ROLES.map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="px-4 py-3">
                  <span
                    className={
                      u.is_active
                        ? "inline-flex rounded-full bg-emerald-50 px-2 py-1 text-xs font-medium text-emerald-700"
                        : "inline-flex rounded-full bg-slate-100 px-2 py-1 text-xs font-medium text-slate-600"
                    }
                  >
                    {u.is_active ? "Active" : "Disabled"}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() =>
                      updateMut.mutate({ id: u.id, is_active: !u.is_active })
                    }
                    className="text-sm font-medium text-slate-700 hover:text-slate-900"
                  >
                    {u.is_active ? "Disable" : "Enable"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}

function CreateUserCard({
  loading,
  error,
  onSubmit,
}: {
  loading: boolean;
  error: unknown;
  onSubmit: (payload: {
    email: string;
    password: string;
    role: Role;
    first_name: string;
    last_name: string;
  }) => Promise<unknown>;
}) {
  const [email, setEmail] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [role, setRole] = useState<Role>("analyst");
  const [password, setPassword] = useState("");

  async function handle(e: FormEvent) {
    e.preventDefault();
    await onSubmit({
      email,
      password,
      role,
      first_name: first,
      last_name: last,
    });
    setEmail("");
    setFirst("");
    setLast("");
    setPassword("");
    setRole("analyst");
  }

  const errMsg = (error as AxiosError<Record<string, string[]>>)?.response?.data;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6">
      <h2 className="text-base font-semibold text-slate-900">Create user</h2>
      <form onSubmit={handle} className="mt-4 grid grid-cols-2 gap-3">
        <input
          required
          type="email"
          placeholder="email@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="col-span-2 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          placeholder="First name"
          value={first}
          onChange={(e) => setFirst(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          placeholder="Last name"
          value={last}
          onChange={(e) => setLast(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={role}
          onChange={(e) => setRole(e.target.value as Role)}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          {ROLES.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
        <input
          required
          type="password"
          minLength={10}
          placeholder="Password (min 10 chars)"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        {errMsg && (
          <p className="col-span-2 text-sm text-rose-600">
            {Object.entries(errMsg)
              .map(([k, v]) => `${k}: ${(v as string[]).join(", ")}`)
              .join(" • ")}
          </p>
        )}
        <button
          type="submit"
          disabled={loading}
          className="col-span-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {loading ? "Creating…" : "Create user"}
        </button>
      </form>
    </section>
  );
}
