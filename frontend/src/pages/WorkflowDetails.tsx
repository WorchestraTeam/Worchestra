import { useState } from "react";
import type { FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { components } from "@/api/schema";
import { Link, useParams } from "react-router";
import { ArrowLeft, LoaderCircle, Pencil } from "lucide-react";

import { api } from "@/api/client";
import WorkflowGraph from "@/components/WorkflowGraph";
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

function WorkflowContent({ workflow }: { workflow: Workflow }) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState("");
  const [yaml, setYaml] = useState("");
  const [saved, setSaved] = useState(false);
  const update = api.useMutation("put", "/v1/workflows/{workflowId}", {
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["get", "/v1/workflows"] }),
        queryClient.invalidateQueries({ queryKey: ["get", "/v1/workflows/{workflowId}"] }),
      ]);
      setEditing(false);
      setSaved(true);
    },
  });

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
        <div className="flex items-center gap-2">
          <Badge variant="secondary">{workflow.dagStatus ?? "unknown"}</Badge>
          <Button variant="outline" onClick={beginEditing} disabled={editing || typeof workflow.yaml !== "string"}>
            <Pencil className="size-4" /> Edit workflow
          </Button>
        </div>
      </div>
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
        <CardHeader><CardTitle>Workflow graph</CardTitle></CardHeader>
        <CardContent><WorkflowGraph /></CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Jobs</CardTitle></CardHeader>
        <CardContent className="space-y-3">
          {!workflow.definition?.jobs?.length ? <p className="text-sm text-muted-foreground">No jobs configured.</p> :
            workflow.definition.jobs.map((job, index) => <div className="rounded-lg border p-3 space-y-2" key={`${job.id}-${index}`}>
              <p className="font-medium">{job.id}</p>
              <p className="text-sm">Script: {job.scriptName}</p>
              {job.environmentRef && <p className="text-sm">Environment: {job.environmentRef}</p>}
              {job.timeoutSeconds !== undefined && <p className="text-sm">Timeout: {job.timeoutSeconds} s</p>}
              <p className="text-sm">Inputs: {job.inputs?.map(input => input.name).join(", ") || "—"}</p>
              <p className="text-sm">Outputs: {job.outputs?.map(output => output.name).join(", ") || "—"}</p>
            </div>)}
        </CardContent>
      </Card>
    </>
  );
}
