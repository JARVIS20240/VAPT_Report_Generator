import { useState, FormEvent, useEffect } from "react";
import { useNotification } from "@/lib/notifications";

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => Promise<void>;
  title: string;
  message: string;
  requireTyping?: string;
  successMessage: string;
}

export function DeleteModal({ isOpen, onClose, onConfirm, title, message, requireTyping, successMessage }: Props) {
  const [typing, setTyping] = useState("");
  const [loading, setLoading] = useState(false);
  const { notify } = useNotification();

  useEffect(() => {
    if (isOpen) {
      setTyping("");
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const disabled = requireTyping ? typing !== requireTyping : false;

  async function handle(e: FormEvent) {
    e.preventDefault();
    if (disabled) return;
    setLoading(true);
    try {
      await onConfirm();
      notify({ type: "success", message: successMessage });
      onClose();
    } catch (err: any) {
      const msg = err.response?.data?.detail ?? err.message ?? "Delete failed";
      notify({ type: "error", message: msg });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
        <h3 className="text-lg font-semibold text-slate-900">{title}</h3>
        <p className="mt-2 text-sm text-slate-600">{message}</p>
        
        <form onSubmit={handle} className="mt-4">
          {requireTyping && (
            <div className="mb-4">
              <label className="block text-xs font-medium text-slate-700">
                Type <strong>{requireTyping}</strong> to confirm
              </label>
              <input
                type="text"
                value={typing}
                onChange={(e) => setTyping(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                autoFocus
              />
            </div>
          )}
          
          <div className="flex justify-end gap-3">
            <button
              type="button"
              onClick={onClose}
              disabled={loading}
              className="rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={disabled || loading}
              className="rounded-md bg-rose-600 px-3 py-2 text-sm font-medium text-white hover:bg-rose-700 disabled:opacity-50"
            >
              {loading ? "Deleting..." : "Delete"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
