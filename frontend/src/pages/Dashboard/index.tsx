import { useAuth } from "@/lib/auth";
import AnalystDashboard from "./AnalystDashboard";
import LeadDashboard from "./LeadDashboard";
import AdminDashboard from "./AdminDashboard";

export default function Dashboard() {
  const { user } = useAuth();
  const role = user?.role;

  // Assumption per Phase 8 design: Viewer role has read-only access to their assigned
  // projects and open reports, so defaulting to AnalystDashboard variant is appropriate.
  if (role === "analyst" || role === "viewer") {
    return <AnalystDashboard />;
  }
  if (role === "lead") {
    return <LeadDashboard />;
  }
  if (role === "admin") {
    return <AdminDashboard />;
  }

  // Fallback for unexpected or loading states
  return null;
}
