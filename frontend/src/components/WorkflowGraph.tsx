import { Background, Controls, MarkerType, ReactFlow } from "@xyflow/react";
import type { Edge, Node } from "@xyflow/react";
import { Workflow } from "lucide-react";
import "@xyflow/react/dist/style.css";

import type { JobState } from "@/lib/workflow-run";

// Presentation model only, not a backend contract.
export type GraphJob = {
  id: string;
  label: string;
  status?: JobState["state"];
};

export type GraphLink = {
  id: string;
  source: string;
  target: string;
  label?: string;
};

export type GraphData = {
  jobs: GraphJob[];
  links: GraphLink[];
};

type Props = {
  graph?: GraphData;
  error?: string;
};

const statusColors = {
  pending: "#64748b",
  running: "#2563eb",
  success: "#15803d",
  failed: "#dc2626",
  skipped: "#94a3b8",
};

export default function WorkflowGraph({ graph, error }: Props) {
  if (error) {
    return <div role="alert" className="rounded-lg border p-6 text-sm text-destructive">{error}</div>;
  }

  if (!graph || !graph.jobs.length) {
    return (
      <div className="flex min-h-64 flex-col items-center justify-center gap-3 rounded-lg border border-dashed p-6 text-center">
        <Workflow className="size-8 text-muted-foreground" />
        <p className="font-medium">{graph ? "No jobs in graph" : "Graph not available yet"}</p>
        <p className="text-sm text-muted-foreground">
          {graph ? "The graph returned by the server is empty." : "Build the DAG to visualize the workflow dependencies."}
        </p>
      </div>
    );
  }

  // The backend supplies jobs in topological order.
  // Assign visual layers only; dependency validation stays on the backend.
  const levels = new Map<string, number>();
  const layers = new Map<number, string[]>();

  for (const job of graph.jobs) {
    const level = graph.links
      .filter(link => link.target === job.id)
      .reduce((depth, link) => Math.max(depth, (levels.get(link.source) ?? 0) + 1), 0);
    levels.set(job.id, level);
    const layer = layers.get(level) ?? [];
    layer.push(job.id);
    layers.set(level, layer);
  }

  const nodes: Node[] = graph.jobs.map(job => {
    const level = levels.get(job.id) ?? 0;
    const layer = layers.get(level) ?? [];
    return {
      id: job.id,
      position: { x: (layer.indexOf(job.id) - (layer.length - 1) / 2) * 260, y: level * 150 },
      data: { label: job.status ? `${job.label} · ${job.status}` : job.label },
      style: {
        width: 200,
        borderColor: job.status ? statusColors[job.status] : "var(--border)",
        borderWidth: job.status ? 2 : 1,
        borderStyle: job.status === "skipped" ? "dashed" : "solid",
        background: "var(--card)",
        color: "var(--card-foreground)",
        borderRadius: 8,
      },
    };
  });

  const edges: Edge[] = graph.links.map(link => ({
    ...link,
    markerEnd: { type: MarkerType.ArrowClosed },
  }));

  return (
    <div className="h-[420px] w-full rounded-lg border bg-card">
      <ReactFlow nodes={nodes} edges={edges} fitView
        nodesDraggable={false} nodesConnectable={false} elementsSelectable={false}
        deleteKeyCode={null} minZoom={0.1} maxZoom={2}>
        <Background />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
