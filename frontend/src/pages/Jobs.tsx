import { useState } from "react";
import { Link } from "react-router";
import { ChevronRight, ListTodo, LoaderCircle, Play, RefreshCw, Search } from "lucide-react";

import { api } from "@/api/client";
import StandaloneJobRun from "@/components/StandaloneJobRun";
import { getApiErrorMessage } from "@/lib/api-error";
import { environmentLabel, workflowLabel } from "@/lib/display";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Empty, EmptyHeader, EmptyMedia, EmptyTitle, EmptyDescription } from "@/components/ui/empty";
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from "@/components/ui/table";

export default function Jobs() {
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<{ workflowId: string; jobId: string } | null>(null);
  const { data, isPending, isError, error, isFetching, refetch } =
    api.useQuery("get", "/v1/workflows");

  const environments = api.useQuery("get", "/v1/environments");

  const jobs = (data ?? []).flatMap(workflow =>
    (workflow.definition?.jobs ?? []).map((job, index) => ({
      job,
      index,
      workflowId: workflow.id,
      workflowName: workflowLabel(workflow),
    })),
  );

  const selectedJob = jobs.find(({ workflowId, job }) =>
    workflowId === selected?.workflowId && job.id === selected?.jobId);

  const query = search.trim().toLowerCase();
  const filtered = jobs.filter(({ job, workflowName, workflowId }) =>
    [job.id, job.scriptName, workflowName, workflowId]
      .some(value => value.toLowerCase().includes(query)),
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">All jobs</h2>
        <Button variant="outline" disabled={isFetching} onClick={() => refetch()}>
          <RefreshCw className="size-4" /> Refresh
        </Button>
      </div>

      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input type="search" aria-label="Search jobs"
          placeholder="Search jobs, workflows, scripts..." value={search}
          onChange={event => setSearch(event.target.value)} className="pl-9" />
      </div>

      {selectedJob && <StandaloneJobRun
        key={JSON.stringify([selectedJob.workflowId, selectedJob.job.id])}
        job={selectedJob.job} workflowName={selectedJob.workflowName}
        ambiguous={jobs.filter(({ job }) => job.id === selectedJob.job.id).length !== 1}
        onClose={() => setSelected(null)} />}

      {isPending ? (
        <div className="flex items-center justify-center gap-2 py-12 text-muted-foreground">
          <LoaderCircle className="size-5 animate-spin" /> Loading jobs...
        </div>
      ) : isError ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to load jobs</AlertTitle>
          <AlertDescription>{getApiErrorMessage(error)}</AlertDescription>
        </Alert>
      ) : !jobs.length ? (
        <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyMedia variant="icon"><ListTodo /></EmptyMedia>
            <EmptyTitle>No jobs yet</EmptyTitle>
            <EmptyDescription>Configure jobs for your workflows.</EmptyDescription>
          </EmptyHeader>
          <Button render={<Link to="/workflows" />}>View workflows</Button>
        </Empty>
      ) : !filtered.length ? (
        <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyMedia variant="icon"><Search /></EmptyMedia>
            <EmptyTitle>No matching jobs</EmptyTitle>
            <EmptyDescription>Try a different search term.</EmptyDescription>
          </EmptyHeader>
          <Button variant="outline" onClick={() => setSearch("")}>Clear search</Button>
        </Empty>
      ) : (
        <div className="rounded-lg border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Job ID</TableHead>
                <TableHead>Workflow</TableHead>
                <TableHead>Script</TableHead>
                <TableHead>Environment</TableHead>
                <TableHead>Timeout</TableHead>
                <TableHead>Run</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {filtered.map(({ job, index, workflowId, workflowName }) => (
                <TableRow key={JSON.stringify([workflowId, job.id, index])}>
                  <TableCell className="font-medium">{job.id}</TableCell>
                  <TableCell>
                    <Link className="text-primary hover:underline" to={`/workflows/${encodeURIComponent(workflowId)}`}>
                      {workflowName}
                    </Link>
                  </TableCell>
                  <TableCell>{job.scriptName}</TableCell>
                  <TableCell title={job.environmentRef}>{environmentLabel(job.environmentRef, environments.data)}</TableCell>
                  <TableCell>{job.timeoutSeconds === undefined ? "—" : `${job.timeoutSeconds} s`}</TableCell>
                  <TableCell>
                    {jobs.filter(item => item.job.id === job.id).length > 1 ? (
                      <span className="text-xs text-muted-foreground" title="Standalone runs require a unique job ID">Duplicate job ID</span>
                    ) : (
                      <Button size="sm" variant="outline"
                        onClick={() => setSelected({ workflowId, jobId: job.id })}>
                        <Play className="size-4" /> Run job
                      </Button>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button variant="ghost" size="icon" aria-label={`View workflow for ${job.id}`}
                      render={<Link to={`/workflows/${encodeURIComponent(workflowId)}`} />}>
                      <ChevronRight className="size-4" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
