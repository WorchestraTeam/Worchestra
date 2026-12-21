import { Navigate, Route, Routes } from "react-router";

import AppLayout from "@/components/AppLayout";

import Workflows from "@/pages/Workflows";
import WorkflowCreate from "@/pages/WorkflowCreate";
import WorkflowDetails from "@/pages/WorkflowDetails";
import Jobs from "@/pages/Jobs";
import Scripts from "@/pages/Scripts";
import Environments from "@/pages/Environments";
import Runs from "@/pages/Runs";
import RunDetails from "@/pages/RunDetails";
import NotFound from "@/pages/NotFound";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route
          index
          element={<Navigate to="/workflows" replace />}
        />

        <Route path="workflows" element={<Workflows />} />

        <Route
          path="workflows/new"
          element={<WorkflowCreate />}
        />

        <Route
          path="workflows/:workflowId"
          element={<WorkflowDetails />}
        />

        <Route path="jobs" element={<Jobs />} />
        <Route path="scripts" element={<Scripts />} />
        <Route path="environments" element={<Environments />} />
        <Route path="runs" element={<Runs />} />
        <Route path="runs/:runId" element={<RunDetails />} />

        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}