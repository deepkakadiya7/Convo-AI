import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Analytics from "./pages/Analytics";
import CallDetailPage from "./pages/CallDetail";
import Calls from "./pages/Calls";
import Console from "./pages/Console";
import Dashboard from "./pages/Dashboard";
import Knowledge from "./pages/Knowledge";
import Monitor from "./pages/Monitor";
import Support from "./pages/Support";

export default function App() {
  return (
    <Routes>
      <Route path="/support" element={<Support />} />
      <Route
        path="*"
        element={
          <Layout>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/console" element={<Console />} />
              <Route path="/monitor" element={<Monitor />} />
              <Route path="/calls" element={<Calls />} />
              <Route path="/calls/:id" element={<CallDetailPage />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/knowledge" element={<Knowledge />} />
              <Route path="*" element={<p className="text-slate-500">Page not found.</p>} />
            </Routes>
          </Layout>
        }
      />
    </Routes>
  );
}
