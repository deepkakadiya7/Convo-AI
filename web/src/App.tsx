import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import type { Role } from "./lib/api";
import { useAuth } from "./lib/auth";
import { EventsProvider } from "./lib/events";
import Analytics from "./pages/Analytics";
import { Login, Signup } from "./pages/Auth";
import CallDetailPage from "./pages/CallDetail";
import Callbacks from "./pages/Callbacks";
import Calls from "./pages/Calls";
import Console from "./pages/Console";
import Dashboard from "./pages/Dashboard";
import Floor from "./pages/Floor";
import Knowledge from "./pages/Knowledge";
import Landing from "./pages/Landing";
import SettingsPage from "./pages/Settings";
import Support from "./pages/Support";
import Team from "./pages/Team";

function Guard({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, ready } = useAuth();
  const loc = useLocation();
  if (!ready) return <Spinner label="Loading your workspace..." />;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname)}`} replace />;
  if (roles && !roles.includes(user.role)) {
    return <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">Your role ({user.role}) doesn't have access to this page. Ask a workspace admin.</div>;
  }
  return <>{children}</>;
}

const MANAGERS: Role[] = ["admin", "supervisor"];

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/support" element={<Navigate to="/support/vaanitel" replace />} />
      <Route path="/support/:slug" element={<Support />} />
      <Route
        path="*"
        element={
          <Guard>
            <EventsProvider>
              <Layout>
                <Routes>
                  <Route path="/dashboard" element={<Dashboard />} />
                  <Route path="/console" element={<Console />} />
                  <Route path="/floor" element={<Guard roles={MANAGERS}><Floor /></Guard>} />
                  <Route path="/monitor" element={<Navigate to="/floor" replace />} />
                  <Route path="/calls" element={<Calls />} />
                  <Route path="/calls/:id" element={<CallDetailPage />} />
                  <Route path="/callbacks" element={<Callbacks />} />
                  <Route path="/analytics" element={<Guard roles={MANAGERS}><Analytics /></Guard>} />
                  <Route path="/knowledge" element={<Knowledge />} />
                  <Route path="/team" element={<Guard roles={MANAGERS}><Team /></Guard>} />
                  <Route path="/settings" element={<SettingsPage />} />
                  <Route path="*" element={<p className="text-slate-500">Page not found.</p>} />
                </Routes>
              </Layout>
            </EventsProvider>
          </Guard>
        }
      />
    </Routes>
  );
}
