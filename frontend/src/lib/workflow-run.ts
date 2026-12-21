import type { components } from "@/api/schema";
import type { GraphData } from "@/components/WorkflowGraph";

export type WorkflowRun = components["schemas"]["WorkflowRun"];
export type JobState = components["schemas"]["WorkflowJobState"];
type DependencyGraph = components["schemas"]["DependencyGraph"];

export function isActiveRun(state: WorkflowRun["state"] | undefined): boolean {
  return state === "pending" || state === "running";
}

export function formatRunTime(value?: string | null): string {
  return value ? new Date(value).toLocaleString() : "—";
}

export function formatDuration(start?: string | null, finish?: string | null): string {
  if (!start || !finish) return "—";
  const elapsed = Date.parse(finish) - Date.parse(start);
  if (!Number.isFinite(elapsed) || elapsed < 0) return "—";
  const seconds = Math.floor(elapsed / 1000);
  if (seconds < 1) return "<1 s";
  if (seconds < 60) return seconds + " s";
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min ${seconds % 60} s`;
}

// The server supplies both connectivity and, during execution, job states.
export function toGraphData(dag: DependencyGraph, states: JobState[] = []): GraphData {
  const statusById = new Map(states.map(job => [job.jobId, job.state]));
  return {
    jobs: (dag.nodes ?? []).map(node => ({
      id: node.jobId,
      label: node.jobId,
      status: statusById.get(node.jobId),
    })),
    links: (dag.edges ?? []).map(edge => ({
      id: JSON.stringify([edge.producerId, edge.consumerId, edge.outputName]),
      source: edge.producerId,
      target: edge.consumerId,
      label: edge.outputName,
    })),
  };
}
