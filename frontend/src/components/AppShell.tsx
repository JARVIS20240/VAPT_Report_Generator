import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

export default function AppShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-slate-50 pb-20">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-3">
          <Link to="/" className="text-sm font-semibold text-slate-900">
            VAPT Central
          </Link>
          <nav className="flex items-center gap-4 text-sm">
            <NavLink
              to="/"
              end
              className={({ isActive }) =>
                cn(
                  "text-slate-600 hover:text-slate-900",
                  isActive && "font-medium text-slate-900",
                )
              }
            >
              Home
            </NavLink>
            <NavLink
              to="/clients"
              className={({ isActive }) =>
                cn(
                  "text-slate-600 hover:text-slate-900",
                  isActive && "font-medium text-slate-900",
                )
              }
            >
              Clients
            </NavLink>
            {user?.role === "admin" && (
              <>
                <NavLink
                  to="/admin/users"
                  className={({ isActive }) =>
                    cn(
                      "text-slate-600 hover:text-slate-900",
                      isActive && "font-medium text-slate-900",
                    )
                  }
                >
                  Users
                </NavLink>
                <NavLink
                  to="/admin/audit"
                  className={({ isActive }) =>
                    cn(
                      "text-slate-600 hover:text-slate-900",
                      isActive && "font-medium text-slate-900",
                    )
                  }
                >
                  Audit
                </NavLink>
                <NavLink
                  to="/admin/ai-calls"
                  className={({ isActive }) =>
                    cn(
                      "text-slate-600 hover:text-slate-900",
                      isActive && "font-medium text-slate-900",
                    )
                  }
                >
                  AI Calls
                </NavLink>
              </>
            )}
            {user && (
              <>
                <span className="text-slate-300">|</span>
                <span className="text-slate-500">
                  {user.email} <span className="text-xs">({user.role})</span>
                </span>
                <button
                  type="button"
                  onClick={() => {
                    navigate("/login", { replace: true, state: {} });
                    logout();
                  }}
                  className="text-slate-600 hover:text-slate-900"
                >
                  Sign out
                </button>
              </>
            )}
          </nav>
        </div>
      </header>
      <Outlet />
    </div>
  );
}
