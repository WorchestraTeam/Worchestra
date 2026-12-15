import { Background, Controls, MarkerType, ReactFlow } from "@xyflow/react";
import type { Edge, Node } from "@xyflow/react";
import { Workflow } from "lucide-react";
import "@xyflow/react/dist/style.css";

// Presentation model only, not a backend contract.
export type GraphJob = {
  id: string;
  label: string;
  status?: "pending" | "running" | "succeeded" | "failed";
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
  succeeded: "#15803d",
  failed: "#dc2626",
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
          {graph ? "The graph returned by the server is empty." : "The graph will appear when DAG data is available from the backend."}
        </p>
      </div>
    );
  }

  // Arrange nodes visually; connectivity is supplied by the caller.
  const nodes: Node[] = graph.jobs.map((job, index) => ({
    id: job.id,
    position: { x: (index % 3) * 240, y: Math.floor(index / 3) * 150 },
    data: { label: job.status ? `${job.label} · ${job.status}` : job.label },
    style: {
      width: 200,
      borderColor: job.status ? statusColors[job.status] : "var(--border)",
      background: "var(--card)",
      color: "var(--card-foreground)",
      borderRadius: 8,
    },
  }));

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
