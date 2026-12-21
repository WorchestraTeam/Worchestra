import { useState } from "react";
import { ArrowLeft, LoaderCircle, RefreshCw } from "lucide-react";
import { Link, useParams } from "react-router";

import { api } from "@/api/client";
import WorkflowGraph from "@/components/WorkflowGraph";
import JobLogs from "@/components/JobLogs";
import JobArtifacts from "@/components/JobArtifacts";
import RunStatusBadge from "@/components/RunStatusBadge";
import { workflowLabel } from "@/lib/display";
import { getApiErrorMessage } from "@/lib/api-error";
import { formatDuration, formatRunTime, isActiveRun, toGraphData } from "@/lib/workflow-run";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from "@/components/ui/table";

export default function RunDetails() {
  const { runId } = useParams();
  const [selectedJobRunId, setSelectedJobRunId] = useState<string | null>(null);
  const [selectedPanel, setSelectedPanel] = useState<"logs" | "artifacts">("logs");

  function togglePanel(jobRunId: string | null | undefined, panel: "logs" | "artifacts") {
    if (!jobRunId) return;
    setSelectedJobRunId(selectedJobRunId === jobRunId && selectedPanel === panel ? null : jobRunId);
    setSelectedPanel(panel);
  }
  const query = api.useQuery("get", "/v1/workflow-runs/{runId}", {
    params: { path: { runId: runId ?? "" } },
  }, {
    enabled: Boolean(runId),
    retry: false,
    refetchInterval: query => isActiveRun(query.state.data?.state) ? 2000 : false,
  });
  const run = query.data;
  const workflows = api.useQuery("get", "/v1/workflows");
  const workflow = workflows.data?.find(item => item.id === run?.workflowId);
  const jobStates = run?.jobStates ?? [];
  const selectedJob = jobStates.find(job => job.runId === selectedJobRunId && job.runId);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" render={<Link to={run ? `/runs?workflowId=${encodeURIComponent(run.workflowId)}` : "/runs"} />}>
          <ArrowLeft className="size-4" /> Back to runs
        </Button>
        <Button variant="outline" disabled={query.isFetching} onClick={() => query.refetch()}>
          <RefreshCw className={`size-4 ${query.isFetching ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>
      {query.isError && <Alert variant="destructive">
        <AlertTitle>{run ? "Unable to refresh run" : "Unable to load run"}</AlertTitle>
        <AlertDescription>{getApiErrorMessage(query.error)}{run && " Showing last received data."}</AlertDescription>
      </Alert>}
      {query.isPending ? (
        <div className="flex items-center justify-center gap-2 py-12 text-muted-foreground">
          <LoaderCircle className="size-5 animate-spin" /> Loading run...
        </div>
      ) : run && (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-xl font-semibold">{workflowLabel(workflow ?? { id: run.workflowId })} · Run</h2>
            <RunStatusBadge state={run.state} />
            {isActiveRun(run.state) && <span className="text-sm text-muted-foreground">Auto-refreshing every 2 seconds</span>}
          </div>
          <Card>
            <CardHeader><CardTitle>Run details</CardTitle></CardHeader>
            <CardContent className="grid gap-3 text-sm sm:grid-cols-2">
              <div><p className="text-muted-foreground">Workflow</p>
                <Link className="break-all text-primary hover:underline" to={`/workflows/${encodeURIComponent(run.workflowId)}`}>{workflowLabel(workflow ?? { id: run.workflowId })}</Link>
              </div>
              <div><p className="text-muted-foreground">Revision</p>{run.workflowRevision}</div>
              <div><p className="text-muted-foreground">Started</p>{formatRunTime(run.startedAt)}</div>
              <div><p className="text-muted-foreground">Finished</p>{formatRunTime(run.finishedAt)}</div>
              <div><p className="text-muted-foreground">Duration</p>{formatDuration(run.startedAt, run.finishedAt)}</div>
            </CardContent>
          </Card>
          {run.failure && <Alert variant="destructive">
            <AlertTitle>{run.failure.code}</AlertTitle>
            <AlertDescription>{run.failure.message}</AlertDescription>
          </Alert>}
          <Card>
            <CardHeader><CardTitle>Execution graph</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              <div className="flex flex-wrap gap-2">
                {(["pending", "running", "success", "failed", "skipped"] as const).map(state =>
                  <RunStatusBadge key={state} state={state} />)}
              </div>
              <WorkflowGraph key={run.id} graph={run.dag ? toGraphData(run.dag, jobStates) : undefined} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Jobs</CardTitle></CardHeader>
            <CardContent>
              <Table>
                <TableHeader><TableRow>
                  <TableHead>Job</TableHead><TableHead>Status</TableHead><TableHead>Started</TableHead>
                  <TableHead>Finished</TableHead><TableHead>Reason</TableHead><TableHead>Logs</TableHead><TableHead>Artifacts</TableHead>
                </TableRow></TableHeader>
                <TableBody>{jobStates.map(job => (
                  <TableRow key={job.jobId}>
                    <TableCell className="font-medium">{job.jobId}</TableCell>
                    <TableCell><RunStatusBadge state={job.state} /></TableCell>
                    <TableCell>{formatRunTime(job.startedAt)}</TableCell>
                    <TableCell>{formatRunTime(job.finishedAt)}</TableCell>
                    <TableCell className="max-w-sm whitespace-normal break-words">{job.reason || "—"}</TableCell>
                    <TableCell>
                      <Button size="sm" variant="outline" disabled={!job.runId}
                        onClick={() => togglePanel(job.runId, "logs")}>
                        {selectedJobRunId && selectedJobRunId === job.runId && selectedPanel === "logs" ? "Hide logs" : "View logs"}
                      </Button>
                    </TableCell>
                    <TableCell>
                      <Button size="sm" variant="outline" disabled={!job.runId}
                        onClick={() => togglePanel(job.runId, "artifacts")}>
                        {selectedJobRunId && selectedJobRunId === job.runId && selectedPanel === "artifacts"
                          ? "Hide artifacts" : "View artifacts"}
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}</TableBody>
              </Table>
              {selectedJob?.runId && selectedPanel === "logs" && <JobLogs key={selectedJob.runId}
                jobId={selectedJob.jobId} runId={selectedJob.runId}
                onClose={() => setSelectedJobRunId(null)} />}
              {selectedJob?.runId && selectedPanel === "artifacts" && <JobArtifacts key={selectedJob.runId}
                jobId={selectedJob.jobId} runId={selectedJob.runId}
                active={selectedJob.state === "pending" || selectedJob.state === "running"}
                onClose={() => setSelectedJobRunId(null)} />}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
