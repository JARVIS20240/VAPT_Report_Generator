import { useState, useEffect, useMemo, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useBlocker } from "react-router-dom";
import { AxiosError } from "axios";
import { Trash2, UserPlus, UserPen, Pencil, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import { useAuth, type Role } from "@/lib/auth";
import { DeleteModal } from "@/components/DeleteModal";
import { useNotification } from "@/lib/notifications";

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

async function patchUser(id: number, payload: Partial<User> & { password?: string }): Promise<User> {
  const { data } = await api.patch<User>(`/users/${id}`, payload);
  return data;
}

async function deleteUser(id: number): Promise<void> {
  await api.delete(`/users/${id}`);
}

export default function AdminUsersPage() {
  const qc = useQueryClient();
  const { user: currentUser } = useAuth();
  const { notify } = useNotification();

  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [userToDelete, setUserToDelete] = useState<User | null>(null);
  const [isManualRefreshing, setIsManualRefreshing] = useState(false);

  // Form fields state
  const [email, setEmail] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [role, setRole] = useState<Role>("analyst");
  const [password, setPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { data: users = [], isLoading, isFetching, refetch } = useQuery({
    queryKey: ["users"],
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
    mutationFn: createUser,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      notify({ type: "success", message: "User created successfully." });
      resetForm();
    },
  });

  const updateMut = useMutation({
    mutationFn: ({ id, ...patch }: Partial<User> & { id: number; password?: string }) =>
      patchUser(id, patch),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["users"] });
      notify({ type: "success", message: `User ${updated.email} updated successfully.` });
      resetForm();
    },
  });

  const quickUpdateMut = useMutation({
    mutationFn: ({ id, ...patch }: Partial<User> & { id: number }) =>
      patchUser(id, patch),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });

  const deleteMut = useMutation({
    mutationFn: deleteUser,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      if (editingUser && userToDelete && editingUser.id === userToDelete.id) {
        resetForm();
      }
    },
  });

  const isAdmin = currentUser?.role === "admin";

  function resetForm() {
    setEditingUser(null);
    setEmail("");
    setFirstName("");
    setLastName("");
    setRole("analyst");
    setPassword("");
  }

  function handleSelectUserForEdit(targetUser: User) {
    if (isDirty) {
      const confirmSwitch = window.confirm(
        "You have unsaved changes in the form. Discard changes and edit this user?"
      );
      if (!confirmSwitch) return;
    }
    setEditingUser(targetUser);
    setEmail(targetUser.email);
    setFirstName(targetUser.first_name || "");
    setLastName(targetUser.last_name || "");
    setRole(targetUser.role);
    setPassword("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // Calculate dirty state
  const isDirty = useMemo(() => {
    if (editingUser) {
      return (
        email !== editingUser.email ||
        firstName !== (editingUser.first_name || "") ||
        lastName !== (editingUser.last_name || "") ||
        role !== editingUser.role ||
        password.length > 0
      );
    }
    return Boolean(
      email.trim() ||
      firstName.trim() ||
      lastName.trim() ||
      role !== "analyst" ||
      password.trim()
    );
  }, [editingUser, email, firstName, lastName, role, password]);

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

  // React Router internal route change blocker
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isDirty && !isSubmitting && currentLocation.pathname !== nextLocation.pathname
  );

  async function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      if (editingUser) {
        const payload: Partial<User> & { id: number; password?: string } = {
          id: editingUser.id,
          email,
          first_name: firstName,
          last_name: lastName,
          role,
        };
        if (password.trim()) {
          payload.password = password.trim();
        }
        await updateMut.mutateAsync(payload);
      } else {
        await createMut.mutateAsync({
          email,
          password,
          role,
          first_name: firstName,
          last_name: lastName,
        });
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  const activeMutation = editingUser ? updateMut : createMut;
  const errMsg = (activeMutation.error as AxiosError<Record<string, string[]>>)?.response?.data;

  return (
    <main className="mx-auto max-w-5xl space-y-8 p-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">User Management</h1>
          <p className="mt-1 text-sm text-slate-500">
            Create, update roles, edit account details, or manage user access across the system.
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

      {/* Top Card: Create New User / Edit User */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs transition-all">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            {editingUser ? (
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                <UserPen className="h-5 w-5" />
              </div>
            ) : (
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                <UserPlus className="h-5 w-5" />
              </div>
            )}
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {editingUser ? `Edit User: ${editingUser.email}` : "Create New User"}
              </h2>
              {editingUser && (
                <p className="text-xs text-slate-500">
                  Update account credentials, profile details, or assigned role.
                </p>
              )}
            </div>
          </div>
          {editingUser && (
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

        <form onSubmit={handleFormSubmit} className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Email / Username <span className="text-rose-500">*</span>
            </label>
            <input
              required
              type="email"
              placeholder="email@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Role</label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
            >
              {ROLES.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">First Name</label>
            <input
              placeholder="First name"
              value={firstName}
              onChange={(e) => setFirstName(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Last Name</label>
            <input
              placeholder="Last name"
              value={lastName}
              onChange={(e) => setLastName(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
            />
          </div>

          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-slate-700">
              {editingUser ? "New Password" : "Password"}{" "}
              {!editingUser && <span className="text-rose-500">*</span>}
              {editingUser && (
                <span className="text-slate-400 font-normal ml-1">
                  (Leave blank to keep existing password)
                </span>
              )}
            </label>
            <input
              type="password"
              required={!editingUser}
              minLength={editingUser ? undefined : 10}
              placeholder={
                editingUser
                  ? "Leave blank to keep current password (or min 10 chars to update)"
                  : "Password (min 10 chars)"
              }
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-hidden"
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
            {editingUser && (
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
                : editingUser
                ? "Save Changes"
                : "Create User"}
            </button>
          </div>
        </form>
      </section>

      {/* Users Table */}
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-200 bg-slate-50/50 px-6 py-4 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">All Registered Users</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Click on an email or name to load the details into the editor above.
            </p>
          </div>
          <span className="text-xs font-medium text-slate-500 bg-slate-200/60 px-2.5 py-1 rounded-full">
            {users.length} {users.length === 1 ? "user" : "users"}
          </span>
        </div>

        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500 bg-slate-50/30">
            <tr>
              <th className="px-6 py-3">Email</th>
              <th className="px-6 py-3">Name</th>
              <th className="px-6 py-3">Role</th>
              <th className="px-6 py-3">Status</th>
              <th className="px-6 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading || isManualRefreshing ? (
              Array.from({ length: 4 }).map((_, idx) => (
                <tr key={idx} className="animate-pulse">
                  <td className="px-6 py-4">
                    <div className="h-4 w-36 rounded-sm bg-slate-200" />
                  </td>
                  <td className="px-6 py-4">
                    <div className="h-4 w-28 rounded-sm bg-slate-200" />
                  </td>
                  <td className="px-6 py-4">
                    <div className="h-6 w-24 rounded-md bg-slate-200" />
                  </td>
                  <td className="px-6 py-4">
                    <div className="h-6 w-20 rounded-full bg-slate-200" />
                  </td>
                  <td className="px-6 py-4 text-right">
                    <div className="ml-auto h-4 w-16 rounded-sm bg-slate-200" />
                  </td>
                </tr>
              ))
            ) : users.length === 0 ? (
              <tr>
                <td className="px-6 py-8 text-center text-slate-500" colSpan={5}>
                  No users found.
                </td>
              </tr>
            ) : (
              users.map((u) => {
                const isSelf = u.id === currentUser?.id;
                const isCurrentlyEditing = editingUser?.id === u.id;

                return (
                  <tr
                    key={u.id}
                    className={`transition-colors ${
                      isCurrentlyEditing
                        ? "bg-indigo-50/60 font-medium"
                        : "hover:bg-slate-50/60"
                    }`}
                  >
                    <td className="px-6 py-3.5">
                      <button
                        type="button"
                        onClick={() => handleSelectUserForEdit(u)}
                        className="group inline-flex items-center gap-1.5 text-left font-medium text-slate-900 hover:text-indigo-600 transition-colors"
                        title="Click to edit user details"
                      >
                        <span>{u.email}</span>
                        <Pencil className="h-3.5 w-3.5 text-slate-400 opacity-0 group-hover:opacity-100 transition-opacity" />
                      </button>
                      {isSelf && (
                        <span className="ml-2 inline-flex items-center rounded-sm bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700">
                          You
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-3.5 text-slate-700">
                      <button
                        type="button"
                        onClick={() => handleSelectUserForEdit(u)}
                        className="text-left hover:text-indigo-600 transition-colors"
                        title="Click to edit user details"
                      >
                        {u.first_name || u.last_name
                          ? `${u.first_name} ${u.last_name}`.trim()
                          : "—"}
                      </button>
                    </td>
                    <td className="px-6 py-3.5">
                      <select
                        value={u.role}
                        disabled={isSelf || !isAdmin}
                        onChange={(e) =>
                          quickUpdateMut.mutate({ id: u.id, role: e.target.value as Role })
                        }
                        className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 shadow-2xs focus:border-indigo-500 focus:outline-hidden disabled:bg-slate-100 disabled:opacity-75"
                      >
                        {ROLES.map((r) => (
                          <option key={r.value} value={r.value}>
                            {r.label}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-6 py-3.5">
                      {/* Single unified Status Dropdown/Selector */}
                      <select
                        value={u.is_active ? "active" : "disabled"}
                        disabled={isSelf || !isAdmin || quickUpdateMut.isPending}
                        onChange={(e) =>
                          quickUpdateMut.mutate({
                            id: u.id,
                            is_active: e.target.value === "active",
                          })
                        }
                        className={`cursor-pointer rounded-full px-2.5 py-1 text-xs font-semibold border transition-all focus:outline-hidden ${
                          u.is_active
                            ? "bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100"
                            : "bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100"
                        } disabled:cursor-not-allowed disabled:opacity-70`}
                      >
                        <option value="active">Active</option>
                        <option value="disabled">Disabled</option>
                      </select>
                    </td>
                    <td className="px-6 py-3.5 text-right">
                      <div className="flex items-center justify-end gap-3">
                        <button
                          type="button"
                          onClick={() => handleSelectUserForEdit(u)}
                          className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-indigo-600 transition-colors"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Edit
                        </button>

                        {isAdmin && (
                          <button
                            type="button"
                            disabled={isSelf || deleteMut.isPending}
                            onClick={() => setUserToDelete(u)}
                            title={isSelf ? "You cannot delete your own account" : "Delete user"}
                            className="inline-flex items-center gap-1 text-xs font-medium text-rose-600 hover:text-rose-800 disabled:opacity-40 transition-colors"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </section>

      {/* Delete Confirmation Modal (matches finding delete with required typing DELETE) */}
      <DeleteModal
        isOpen={!!userToDelete}
        onClose={() => setUserToDelete(null)}
        onConfirm={async () => {
          if (userToDelete) {
            await deleteMut.mutateAsync(userToDelete.id);
          }
        }}
        title="Delete user"
        message={`Delete user "${userToDelete?.email}" and remove their access? This action cannot be undone.`}
        requireTyping="DELETE"
        successMessage={`User ${userToDelete?.email} deleted successfully.`}
      />

      {/* Unsaved Changes Blocker Modal */}
      {blocker.state === "blocked" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">Unsaved Changes</h3>
            <p className="mt-2 text-sm text-slate-600">
              You have unsaved changes in the user form. Leave without saving?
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
