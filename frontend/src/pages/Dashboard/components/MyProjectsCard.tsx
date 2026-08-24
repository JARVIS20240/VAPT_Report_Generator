import { Link } from "react-router-dom";
import { FolderKanban, ArrowRight, Building2 } from "lucide-react";
import type { MyProjectSummary } from "@/lib/types";

interface MyProjectsCardProps {
  projects: MyProjectSummary[];
}

export function MyProjectsCard({ projects }: MyProjectsCardProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs flex flex-col h-full">
      <div className="flex items-center justify-between border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2">
          <FolderKanban className="h-5 w-5 text-indigo-600" />
          <h3 className="text-base font-semibold text-slate-900">My Projects</h3>
        </div>
        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600">
          {projects.length}
        </span>
      </div>

      <div className="mt-4 flex-1">
        {projects.length === 0 ? (
          <div className="flex h-36 flex-col items-center justify-center text-center">
            <FolderKanban className="h-8 w-8 text-slate-300" />
            <p className="mt-2 text-sm font-medium text-slate-600">No projects assigned</p>
            <p className="text-xs text-slate-400">You will see projects once a lead assigns you</p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {projects.map((project) => (
              <li key={project.id}>
                <Link
                  to={`/projects/${project.id}`}
                  className="group flex items-center justify-between py-3 px-1 transition-colors hover:bg-slate-50/80 rounded-lg"
                >
                  <div className="min-w-0 pr-2">
                    <p className="truncate text-sm font-medium text-slate-900 group-hover:text-indigo-600">
                      {project.name}
                    </p>
                    <div className="flex items-center gap-1.5 mt-0.5 text-xs text-slate-500">
                      <Building2 className="h-3.5 w-3.5 text-slate-400" />
                      <span className="truncate">{project.client_name || "Internal / No Client"}</span>
                    </div>
                  </div>
                  <ArrowRight className="h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-1 group-hover:text-indigo-600" />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
