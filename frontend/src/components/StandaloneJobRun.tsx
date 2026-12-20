import { useState, type FormEvent } from "react";
import { Play, RefreshCw } from "lucide-react";

import { api } from "@/api/client";
import type { components } from "@/api/schema";
import JobLogs from "@/components/JobLogs";
import JobArtifacts from "@/components/JobArtifacts";
import RunStatusBadge from "@/components/RunStatusBadge";
import { getApiErrorMessage } from "@/lib/api-error";
import { formatRunTime } from "@/lib/workflow-run";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

type Job = components["schemas"]["WorkflowJobDefinition"];
type Binding = { jobId: string; outputName: string; artifactId: string };
type Props = {
  job: Job;
  workflowName: string;
  ambiguous: boolean;
  onClose: () => void;
};

function parseSource(ref: string) {
  const parts = ref.split(ref.includes("/") ? "/" : ".");
  if (parts.length !== 2 || !parts[0] || !parts[1]) return null;
  return { jobId: parts[0], outputName: parts[1] };
}

export default function StandaloneJobRun({ job, workflowName, ambiguous, onClose }: Props) {
  const [artifactIds, setArtifactIds] = useState<Record<string, string>>({});
  const [variablesText, setVariablesText] = useState("{}");
  const [validationError, setValidationError] = useState("");
  const [runId, setRunId] = useState<string | null>(null);
  const [panel, setPanel] = useState<"logs" | "artifacts" | null>(null);
  const start = api.useMutation("post", "/v1/job-runs");
  const status = api.useQuery("get", "/v1/job-runs/{runId}", {
    params: { path: { runId: runId ?? "" } },
  }, {
    enabled: Boolean(runId),
    retry: false,
    refetchInterval: query => {
      const state = query.state.data?.state;
      return state === "pending" || state === "running" ? 2000 : false;
    },
  });
  const run = status.data;
  const active = run?.state === "pending" || run?.state === "running";
  const upstream = (job.inputs ?? []).filter(input => input.sourceKind === "jobOutput");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (ambiguous || start.isPending || active || (runId && !run)) return;
    setValidationError("");
    start.reset();

    let variables: Record<string, unknown>;
    try {
      const parsed: unknown = JSON.parse(variablesText);
      if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("Variables must be a JSON object.");
      }
      variables = parsed as Record<string, unknown>;
    } catch {
      setValidationError('Variables must be a valid JSON object, e.g. {"limit": 10}.');
      return;
    }

    const bindings = new Map<string, Binding>();
    for (const input of upstream) {
      const source = parseSource(input.sourceRef ?? "");
      if (!source) {
        setValidationError("Invalid source reference for input " + input.name + ".");
        return;
      }
      const key = JSON.stringify([source.jobId, source.outputName]);
      const id = (artifactIds[key] ?? "").trim();
      if (!id && (input.required ?? true)) {
        setValidationError("Artifact ID is required for " + input.name + ".");
        return;
      }
      if (id) bindings.set(key, { ...source, artifactId: id });
    }

    start.mutate({
      body: {
        jobId: job.id,
        context: {
          id: crypto.randomUUID(),
          upstreamArtifacts: Array.from(bindings.values()),
          variables,
        },
      },
    }, {
      onSuccess: result => {
        setRunId(result.id);
        setPanel(null);
      },
    });
  }

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle>Run job · {job.id}</CardTitle>
        <Button variant="ghost" onClick={onClose}>Close</Button>
      </CardHeader>
      <CardContent className="space-y-4">
        <p className="text-sm text-muted-foreground">{workflowName} · {job.scriptName}</p>
        <form className="space-y-3" onSubmit={submit}>
          {ambiguous && <Alert variant="destructive">
            <AlertTitle>Duplicate job ID</AlertTitle>
            <AlertDescription>Use a globally unique job ID for standalone execution.</AlertDescription>
          </Alert>}
          {upstream.length > 0 && <p className="text-sm">
            Enter artifact IDs from a previous successful run of each producer job.
            Standalone execution does not run its dependencies.
          </p>}
          {upstream.map(input => {
            const source = parseSource(input.sourceRef ?? "");
            const key = JSON.stringify([source?.jobId, source?.outputName]);
            return (
              <label key={input.name} className="block space-y-1 text-sm">
                <span>{input.name} · {input.sourceRef ?? "Unknown source"}{(input.required ?? true) ? " (required)" : " (optional)"}</span>
                <Input value={artifactIds[key] ?? ""} placeholder="Artifact ID"
                  required={input.required ?? true}
                  onChange={event => setArtifactIds(previous => ({ ...previous, [key]: event.target.value }))} />
              </label>
            );
          })}
          <label className="block space-y-1 text-sm">
            <span>Context variables (JSON, optional)</span>
            <textarea className="min-h-20 w-full rounded-md border bg-background p-2 font-mono text-sm"
              value={variablesText} onChange={event => setVariablesText(event.target.value)} />
          </label>
          {validationError && <Alert variant="destructive">
            <AlertTitle>Invalid run context</AlertTitle>
            <AlertDescription>{validationError}</AlertDescription>
          </Alert>}
          {start.isError && <Alert variant="destructive">
            <AlertTitle>Unable to start job</AlertTitle>
            <AlertDescription>{getApiErrorMessage(start.error)}</AlertDescription>
          </Alert>}
          <Button type="submit" disabled={ambiguous || start.isPending || active || Boolean(runId && !run)}>
            <Play className="size-4" /> {start.isPending ? "Starting..." : "Run job"}
          </Button>
        </form>

        {runId && <section className="space-y-3 rounded-lg border p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <h3 className="font-semibold">Job run</h3>
              {run && <RunStatusBadge state={run.state} />}
            </div>
            <Button size="sm" variant="outline" disabled={status.isFetching} onClick={() => status.refetch()}>
              <RefreshCw className="size-4" /> Refresh
            </Button>
          </div>
          <div className="break-all text-sm"><span className="text-muted-foreground">Run ID: </span>{runId}</div>
          {status.isPending && <p className="text-sm text-muted-foreground">Loading status...</p>}
          {status.isError && <Alert variant="destructive">
            <AlertTitle>Unable to load job status</AlertTitle>
            <AlertDescription>{getApiErrorMessage(status.error)}</AlertDescription>
          </Alert>}
          {active && <p className="text-xs text-muted-foreground">Auto-refreshing every 2 seconds</p>}
          {run && <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div><dt className="text-muted-foreground">Started</dt><dd>{formatRunTime(run.startedAt)}</dd></div>
            <div><dt className="text-muted-foreground">Finished</dt><dd>{formatRunTime(run.finishedAt)}</dd></div>
            <div><dt className="text-muted-foreground">Exit code</dt><dd>{run.exitCode ?? "—"}</dd></div>
            <div><dt className="text-muted-foreground">Timed out</dt><dd>{run.timedOut == null ? "—" : run.timedOut ? "Yes" : "No"}</dd></div>
          </dl>}
          {run?.failure && <Alert variant="destructive">
            <AlertTitle>{run.failure.code}</AlertTitle>
            <AlertDescription>{run.failure.message}</AlertDescription>
          </Alert>}
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={() => setPanel(panel === "logs" ? null : "logs")}>
              {panel === "logs" ? "Hide logs" : "View logs"}
            </Button>
            <Button size="sm" variant="outline" onClick={() => setPanel(panel === "artifacts" ? null : "artifacts")}>
              {panel === "artifacts" ? "Hide artifacts" : "View artifacts"}
            </Button>
          </div>
          {panel === "logs" && <JobLogs key={runId} jobId={job.id} runId={runId} onClose={() => setPanel(null)} />}
          {panel === "artifacts" && <JobArtifacts key={runId} jobId={job.id} runId={runId}
            active={active} onClose={() => setPanel(null)} />}
        </section>}
      </CardContent>
    </Card>
  );
}
