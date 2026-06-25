import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

type HealthResponse = { status: string };

async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await api.get<HealthResponse>("/health");
  return data;
}

function App() {
  const { user } = useAuth();
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const ok = data?.status === "ok";

  return (
    <main className="mx-auto max-w-5xl p-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">
          Welcome, {user?.first_name || user?.email}
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Signed in as <span className="font-medium">{user?.role}</span>.
        </p>

        <div className="mt-6 flex items-center gap-3">
          <span
            className={cn(
              "inline-flex h-3 w-3 rounded-full",
              isLoading && "bg-slate-300 animate-pulse",
              ok && "bg-emerald-500",
              isError && "bg-rose-500",
            )}
          />
          <span className="text-sm font-medium">
            {isLoading && "Checking API…"}
            {ok && "API OK"}
            {isError && `API error: ${(error as Error).message}`}
          </span>
        </div>
      </div>
    </main>
  );
}

export default App;
