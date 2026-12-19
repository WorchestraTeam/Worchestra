import { Badge } from "@/components/ui/badge";
import type { JobState } from "@/lib/workflow-run";

const statusStyles: Record<JobState["state"], string> = {
  pending: "bg-slate-500/10 text-slate-600 dark:text-slate-300",
  running: "bg-blue-500/10 text-blue-700 dark:text-blue-300",
  success: "bg-green-500/10 text-green-700 dark:text-green-300",
  failed: "bg-red-500/10 text-red-700 dark:text-red-300",
  skipped: "bg-muted text-muted-foreground",
};

export default function RunStatusBadge({ state }: { state: JobState["state"] }) {
  return <Badge variant="outline" className={statusStyles[state]}>{state}</Badge>;
}
