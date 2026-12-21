import { ChevronRight, History, LoaderCircle, RefreshCw } from "lucide-react";
import { Link, useSearchParams } from "react-router";

import { api } from "@/api/client";
import RunStatusBadge from "@/components/RunStatusBadge";
import { getApiErrorMessage } from "@/lib/api-error";
import { shortId, workflowLabel } from "@/lib/display";
import { formatDuration, formatRunTime, isActiveRun } from "@/lib/workflow-run";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Empty, EmptyHeader, EmptyMedia, EmptyTitle, EmptyDescription } from "@/components/ui/empty";
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from "@/components/ui/table";

export default function Runs() {
  const [searchParams, setSearchParams] = useSearchParams();
  const workflows = api.useQuery("get", "/v1/workflows");
  const workflowId = searchParams.get("workflowId") ?? workflows.data?.[0]?.id ?? "";
  const runs = api.useQuery("get", "/v1/workflows/{workflowId}/runs", {
    params: { path: { workflowId } },
  }, {
    enabled: Boolean(workflowId),
    retry: false,
    refetchInterval: query => query.state.data?.some(run => isActiveRun(run.state)) ? 2000 : false,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="w-full max-w-sm space-y-2">
          <Label htmlFor="run-workflow">Workflow</Label>
          <select id="run-workflow" className="h-9 w-full rounded-lg border border-input bg-background px-2 text-sm"
            value={workflowId} disabled={workflows.isPending}
            onChange={event => setSearchParams({ workflowId: event.target.value })}>
            <option value="">Select workflow</option>
            {workflowId && !workflows.data?.some(workflow => workflow.id === workflowId) &&
              <option value={workflowId}>{workflowLabel({ id: workflowId })}</option>}
            {(workflows.data ?? []).map(workflow =>
              <option key={workflow.id} value={workflow.id}>{workflowLabel(workflow)}</option>)}
          </select>
        </div>
        <Button variant="outline" disabled={workflows.isFetching || runs.isFetching}
          onClick={() => { void workflows.refetch(); if (workflowId) void runs.refetch(); }}>
          <RefreshCw className="size-4" /> Refresh
        </Button>
      </div>
      {workflows.isError && <Alert variant="destructive">
        <AlertTitle>Unable to load workflows</AlertTitle>
        <AlertDescription>{getApiErrorMessage(workflows.error)}</AlertDescription>
      </Alert>}
      {workflows.isPending || (workflowId && runs.isPending) ? (
        <div className="flex items-center justify-center gap-2 py-12 text-muted-foreground">
          <LoaderCircle className="size-5 animate-spin" /> Loading runs...
        </div>
      ) : !workflowId ? (
        <Empty className="border border-dashed">
          <EmptyHeader><EmptyMedia variant="icon"><History /></EmptyMedia>
            <EmptyTitle>Select a workflow</EmptyTitle>
            <EmptyDescription>Choose a workflow to view its execution history.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : runs.isError ? (
        <Alert variant="destructive"><AlertTitle>Unable to load runs</AlertTitle>
          <AlertDescription>{getApiErrorMessage(runs.error)}</AlertDescription>
        </Alert>
      ) : !runs.data?.length ? (
        <Empty className="border border-dashed">
          <EmptyHeader><EmptyMedia variant="icon"><History /></EmptyMedia>
            <EmptyTitle>No runs yet</EmptyTitle>
            <EmptyDescription>Start this workflow to view its execution results.</EmptyDescription>
          </EmptyHeader>
          <Button render={<Link to={`/workflows/${encodeURIComponent(workflowId)}`} />}>View workflow</Button>
        </Empty>
      ) : (
        <div className="rounded-lg border bg-card">
          <Table>
            <TableHeader><TableRow>
              <TableHead>Run</TableHead><TableHead>Revision</TableHead><TableHead>Status</TableHead>
              <TableHead>Started</TableHead><TableHead>Finished</TableHead><TableHead>Duration</TableHead><TableHead />
            </TableRow></TableHeader>
            <TableBody>{runs.data.map(run => (
              <TableRow key={run.id}>
                <TableCell className="font-mono text-xs">
                  <Link className="text-primary hover:underline" to={`/runs/${encodeURIComponent(run.id)}`} title={run.id}>{shortId(run.id)}</Link>
                </TableCell>
                <TableCell>{run.workflowRevision}</TableCell>
                <TableCell><RunStatusBadge state={run.state} /></TableCell>
                <TableCell>{formatRunTime(run.startedAt)}</TableCell>
                <TableCell>{formatRunTime(run.finishedAt)}</TableCell>
                <TableCell className="tabular-nums">{formatDuration(run.startedAt, run.finishedAt)}</TableCell>
                <TableCell className="text-right">
                  <Button variant="ghost" size="icon" aria-label="View run" render={<Link to={`/runs/${encodeURIComponent(run.id)}`} />}>
                    <ChevronRight className="size-4" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}</TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
