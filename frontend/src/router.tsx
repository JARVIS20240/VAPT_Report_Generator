import { Navigate, createBrowserRouter } from "react-router-dom";

import Dashboard from "./pages/Dashboard";
import AppShell from "./components/AppShell";
import { ProtectedRoute, RoleGate } from "./lib/auth";
import LoginPage from "./pages/Login";
import AdminUsersPage from "./pages/Admin/Users";
import AdminAuditPage from "./pages/Admin/Audit";
import AdminAICallsPage from "./pages/Admin/AICalls";
import ClientsListPage from "./pages/Clients";
import ClientDetailPage from "./pages/Clients/Detail";
import ProjectDetailPage from "./pages/Projects/Detail";
import ReportDetailPage from "./pages/Reports/Detail";
import FindingsListPage from "./pages/Reports/Findings/List";
import FindingNewPage from "./pages/Reports/Findings/New";
import FindingEditorPage from "./pages/Reports/Findings/Edit";
import ContextTab from "./pages/Reports/ContextTab";
import { ExportTab, PreviewTab } from "./pages/Reports/tabs";

export const router = createBrowserRouter([
  {
    path: "/login",
    element: <LoginPage />,
  },
  {
    element: (
      <ProtectedRoute>
        <AppShell />
      </ProtectedRoute>
    ),
    children: [
      { path: "/", element: <Dashboard /> },
      { path: "/clients", element: <ClientsListPage /> },
      { path: "/clients/:id", element: <ClientDetailPage /> },
      { path: "/projects/:id", element: <ProjectDetailPage /> },
      {
        path: "/reports/:id",
        element: <ReportDetailPage />,
        children: [
          { index: true, element: <Navigate to="findings" replace /> },
          { path: "context", element: <ContextTab /> },
          { path: "findings", element: <FindingsListPage /> },
          { path: "findings/new", element: <FindingNewPage /> },
          { path: "findings/:fid", element: <FindingEditorPage /> },
          { path: "preview", element: <PreviewTab /> },
          { path: "export", element: <ExportTab /> },
        ],
      },
      {
        path: "/admin/users",
        element: (
          <RoleGate roles={["admin"]}>
            <AdminUsersPage />
          </RoleGate>
        ),
      },
      {
        path: "/admin/audit",
        element: (
          <RoleGate roles={["admin"]}>
            <AdminAuditPage />
          </RoleGate>
        ),
      },
      {
        path: "/admin/ai-calls",
        element: (
          <RoleGate roles={["admin"]}>
            <AdminAICallsPage />
          </RoleGate>
        ),
      },
    ],
  },
]);
