import { useState } from "react";
import type { FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { components } from "@/api/schema";
import { Link, useNavigate, useParams } from "react-router";
import { ArrowLeft, LoaderCircle, Pencil, Plus, Play, History, Workflow as WorkflowIcon } from "lucide-react";

import { api } from "@/api/client";
import WorkflowGraph from "@/components/WorkflowGraph";
import JobForm from "@/components/JobForm";
import type { Job } from "@/lib/job-yaml";
import { toGraphData } from "@/lib/workflow-run";
import { getApiErrorMessage } from "@/lib/api-error";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";

import {
  Alert,
  AlertTitle,
  AlertDescription,
} from "@/components/ui/alert";

export default function WorkflowDetails() {
  const { workflowId } = useParams();

  const {
    data: workflow,
    isPending,
    isError,
    error,
  } = api.useQuery(
    "get",
    "/v1/workflows/{workflowId}",
    {
      params: {
        path: {
          workflowId: workflowId ?? "",
        },
      },
    },
    {
      enabled: Boolean(workflowId),
    }
  );

  return (
    <div className="space-y-6">
      <Button
        variant="ghost"
        render={<Link to="/workflows" />}
      >
        <ArrowLeft className="size-4" />
        Back to workflows
      </Button>

      {isPending ? (
        <div className="flex items-center justify-center gap-2 py-12 text-muted-foreground">
          <LoaderCircle className="size-5 animate-spin" />
          Loading workflow...
        </div>
      ) : isError ? (
        <Alert variant="destructive">
          <AlertTitle>
            Unable to load workflow
          </AlertTitle>

          <AlertDescription>
            {getApiErrorMessage(error)}
          </AlertDescription>
        </Alert>
      ) : workflow ? (
        <>
          <WorkflowContent key={workflow.id} workflow={workflow} />
        </>
      ) : null}
    </div>
  );
}
type Workflow = components["schemas"]["WorkflowDetails"];

const DAG_PATH = "/v1/workflows/{workflowId}/dag";

function isInvalidDag(error: unknown): boolean {
  return typeof error === "object" && error !== null &&
    "valid" in error && error.valid === false &&
    "errors" in error && Array.isArray(error.errors);
}

function WorkflowContent({ workflow }: { workflow: Workflow }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState("");
  const [yaml, setYaml] = useState("");
  const [saved, setSaved] = useState(false);
  const [jobEditor, setJobEditor] = useState<{ job?: Job } | null>(null);

  const environments = api.useQuery("get", "/v1/environments");

  const dagParams = { params: { path: { workflowId: workflow.id } } };
  const hasDag = workflow.dagStatus === "valid" || workflow.dagStatus === "invalid";
  const dagQuery = api.useQuery("get", DAG_PATH, dagParams, {
    enabled: hasDag,
    retry: false,
  });
  const dag = hasDag && dagQuery.data?.workflowRevision === workflow.revision
    ? dagQuery.data
    : undefined;

  const buildDag = api.useMutation("post", DAG_PATH, {
    // The backend saves both valid DAGs and invalid DAGs (HTTP 422).
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["get", "/v1/workflows"] }),
        queryClient.invalidateQueries({ queryKey: ["get", "/v1/workflows/{workflowId}"] }),
      ]);
      await queryClient.invalidateQueries({ queryKey: ["get", DAG_PATH] });
    },
  });

  const startRun = api.useMutation("post", "/v1/workflows/{workflowId}/runs", {
    onSuccess: run => {
      void queryClient.invalidateQueries({ queryKey: ["get", "/v1/workflows/{workflowId}/runs"] });
      navigate(`/runs/${encodeURIComponent(run.id)}`);
    },
  });
  const update = api.useMutation("put", "/v1/workflows/{workflowId}", {
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["get", "/v1/workflows"] }),
        queryClient.invalidateQueries({ queryKey: ["get", "/v1/workflows/{workflowId}"] }),
      ]);
      await queryClient.invalidateQueries({ queryKey: ["get", DAG_PATH] });
      buildDag.reset();
      setEditing(false);
      setJobEditor(null);
      setSaved(true);
    },
  });

  const canRun = Boolean(dag?.valid && dag.nodes?.length && !dagQuery.isError &&
    !editing && !jobEditor && !update.isPending && !buildDag.isPending && !startRun.isPending);

  function openJobEditor(job?: Job) {
    setSaved(false);
    update.reset();
    setJobEditor({ job });
  }

  function saveJob(nextYaml: string) {
    update.mutate({
      params: { path: { workflowId: workflow.id } },
      body: { name: workflow.name, yaml: nextYaml },
    });
  }

  function beginEditing() {
    setName(workflow.name ?? "");
    setYaml(workflow.yaml);
    setSaved(false);
    update.reset();
    setEditing(true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (update.isPending || !yaml.trim()) return;
    update.mutate({
      params: { path: { workflowId: workflow.id } },
      body: { name: name.trim(), yaml },
    });
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-semibold">{workflow.name || workflow.id}</h2>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={workflow.dagStatus === "invalid" ? "destructive" : "secondary"}>{workflow.dagStatus ?? "unknown"}</Badge>
          <Button variant="outline" onClick={beginEditing} disabled={editing || Boolean(jobEditor) || update.isPending || buildDag.isPending || startRun.isPending || typeof workflow.yaml !== "string"}>
            <Pencil className="size-4" /> Edit workflow
          </Button>
          <Button variant="outline" render={<Link to={`/runs?workflowId=${encodeURIComponent(workflow.id)}`} />}>
            <History className="size-4" /> Run history
          </Button>
          <Button type="button" disabled={!canRun}
            onClick={() => startRun.mutate({ ...dagParams, body: {} })}>
            {startRun.isPending ? <LoaderCircle className="size-4 animate-spin" /> : <Play className="size-4" />}
            Run workflow
          </Button>
        </div>
      </div>
      {startRun.isError && <Alert variant="destructive">
        <AlertTitle>Unable to start workflow</AlertTitle>
        <AlertDescription className="whitespace-pre-wrap">{getApiErrorMessage(startRun.error)}</AlertDescription>
      </Alert>}
      {saved && <Alert><AlertDescription>Workflow updated successfully.</AlertDescription></Alert>}
      <Card>
        <CardHeader><CardTitle>Workflow details</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          <p className="text-sm text-muted-foreground">Workflow ID</p>
          <p className="break-all font-mono text-sm">{workflow.id}</p>
          <p className="text-sm">Revision: {workflow.revision}</p>
        </CardContent>
      </Card>
      {editing ? <Card>
        <CardHeader>
          <CardTitle>Edit workflow</CardTitle>
          <CardDescription>
            Edit the original YAML configuration. Formatting and comments are preserved.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-4">
            <fieldset disabled={update.isPending} className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="edit-name">Workflow name</Label>
                <Input id="edit-name" value={name} onChange={e => setName(e.target.value)} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="edit-yaml">YAML configuration</Label>
                <Textarea id="edit-yaml" required value={yaml} onChange={e => setYaml(e.target.value)}
                  className="min-h-64 font-mono" />
              </div>
              <div className="flex gap-2">
                <Button type="submit" disabled={update.isPending || !yaml.trim()}>
                  {update.isPending && <LoaderCircle className="size-4 animate-spin" />} Save changes
                </Button>
                <Button type="button" variant="outline" onClick={() => setEditing(false)}>Cancel</Button>
              </div>
            </fieldset>
            {update.isError && <Alert variant="destructive"><AlertTitle>Unable to update workflow</AlertTitle>
              <AlertDescription className="whitespace-pre-wrap">{getApiErrorMessage(update.error)}</AlertDescription></Alert>}
          </form>
        </CardContent>
      </Card> : <Card>
        <CardHeader><CardTitle>Workflow YAML</CardTitle></CardHeader>
        <CardContent><pre className="overflow-auto rounded-lg bg-muted p-4 font-mono text-sm">
          {workflow.yaml ?? "Workflow configuration is unavailable."}
        </pre></CardContent>
      </Card>}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle>Workflow graph</CardTitle>
            <Button
              type="button"
              disabled={editing || Boolean(jobEditor) || update.isPending || buildDag.isPending || startRun.isPending}
              onClick={() => buildDag.mutate(dagParams)}
            >
              {buildDag.isPending
                ? <LoaderCircle className="size-4 animate-spin" />
                : <WorkflowIcon className="size-4" />}
              {hasDag ? "Rebuild DAG" : "Build DAG"}
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {buildDag.isError && !isInvalidDag(buildDag.error) && (
            <Alert variant="destructive">
              <AlertTitle>Unable to build DAG</AlertTitle>
              <AlertDescription className="whitespace-pre-wrap">
                {getApiErrorMessage(buildDag.error)}
              </AlertDescription>
            </Alert>
          )}
          {buildDag.isPending || (hasDag && !dag && dagQuery.isFetching) ? (
            <div className="flex items-center justify-center gap-2 py-12 text-muted-foreground">
              <LoaderCircle className="size-5 animate-spin" />
              {buildDag.isPending ? "Building DAG..." : "Loading DAG..."}
            </div>
          ) : hasDag && dagQuery.isError ? (
            <Alert variant="destructive">
              <AlertTitle>Unable to load DAG</AlertTitle>
              <AlertDescription>{getApiErrorMessage(dagQuery.error)}</AlertDescription>
              <Button variant="outline" size="sm" onClick={() => dagQuery.refetch()}>
                Retry
              </Button>
            </Alert>
          ) : dag && !dag.valid ? (
            <Alert variant="destructive">
              <AlertTitle>Invalid DAG</AlertTitle>
              <AlertDescription>
                {dag.errors?.length ? (
                  <ul className="list-disc space-y-1 pl-4">
                    {dag.errors.map((error, index) => (
                      <li key={index}>{error.kind}: {error.reason}</li>
                    ))}
                  </ul>
                ) : "Check the workflow dependencies."}
              </AlertDescription>
            </Alert>
          ) : (
            <WorkflowGraph
              key={dag?.builtAt ?? workflow.revision}
              graph={dag ? toGraphData(dag) : undefined}
            />
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between gap-3">
            <CardTitle>Jobs</CardTitle>
            <Button type="button" disabled={editing || Boolean(jobEditor) || update.isPending || buildDag.isPending || startRun.isPending}
              onClick={() => openJobEditor()}>
              <Plus className="size-4" /> Add job
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {jobEditor && <JobForm
            key={jobEditor.job?.id ?? "new"}
            yaml={workflow.yaml}
            job={jobEditor.job}
            jobs={workflow.definition?.jobs ?? []}
            busy={update.isPending}
            error={update.isError ? getApiErrorMessage(update.error) : undefined}
            onSave={saveJob}
            onCancel={() => { setJobEditor(null); update.reset(); }}
          />}
          {!workflow.definition?.jobs?.length ? <p className="text-sm text-muted-foreground">No jobs configured.</p> :
            workflow.definition.jobs.map((job, index) => <div className="rounded-lg border p-3 space-y-2" key={`${job.id}-${index}`}>
              <div className="flex items-center justify-between gap-3">
                <p className="font-medium">{job.id}</p>
                <Button type="button" variant="outline" size="sm"
                  disabled={editing || Boolean(jobEditor) || update.isPending || buildDag.isPending || startRun.isPending}
                  onClick={() => openJobEditor(job)}>
                  <Pencil className="size-4" /> Edit job
                </Button>
              </div>
              <p className="text-sm">Script: {job.scriptName}</p>
              <p className="text-sm">Environment: {environments.data?.find(item => item.id === job.environmentRef)?.name ?? job.environmentRef ?? "Default"}</p>
              {job.timeoutSeconds !== undefined && <p className="text-sm">Timeout: {job.timeoutSeconds} s</p>}
              <p className="text-sm">Inputs: {job.inputs?.map(input => input.name).join(", ") || "—"}</p>
              <p className="text-sm">Outputs: {job.outputs?.map(output => output.name).join(", ") || "—"}</p>
            </div>)}
        </CardContent>
      </Card>
    </>
  );
}
