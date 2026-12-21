import { useState } from "react";
import type { FormEvent } from "react";
import { LoaderCircle, Plus, Trash2 } from "lucide-react";

import { api } from "@/api/client";
import { environmentLabel, shortId } from "@/lib/display";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { artifactTypes, makeJobDraft, updateJobYaml } from "@/lib/job-yaml";
import type { ArtifactType, InputDraft, Job, JobDraft, PortDraft } from "@/lib/job-yaml";

type Props = {
  yaml: string;
  job?: Job;
  jobs: Job[];
  busy: boolean;
  error?: string;
  onSave: (yaml: string) => void;
  onCancel: () => void;
};

const selectClass = "h-8 w-full rounded-lg border border-input bg-background px-2 text-sm";

function PortFields({ port, onChange }: { port: PortDraft; onChange: (value: PortDraft) => void }) {
  return (
    <>
      <Label className="block space-y-2">Name
        <Input required value={port.name} onChange={e => onChange({ ...port, name: e.target.value })} />
      </Label>
      <Label className="block space-y-2">Type
        <select className={selectClass} value={port.type}
          onChange={e => onChange({ ...port, type: e.target.value as ArtifactType })}>
          {artifactTypes.map(type => <option key={type}>{type}</option>)}
        </select>
      </Label>
      <Label className="flex items-center gap-2 self-end pb-2">
        <input type="checkbox" checked={port.required}
          onChange={e => onChange({ ...port, required: e.target.checked })} />
        Required
      </Label>
    </>
  );
}

export default function JobForm({ yaml, job, jobs, busy, error, onSave, onCancel }: Props) {
  const [initial] = useState(() => {
    try {
      return { draft: makeJobDraft(job), error: "" };
    } catch (error) {
      return { draft: makeJobDraft(), error: error instanceof Error ? error.message : "Cannot edit job." };
    }
  });
  const [draft, setDraft] = useState<JobDraft>(initial.draft);
  const [localError, setLocalError] = useState(initial.error);
  const scripts = api.useQuery("get", "/v1/scripts");
  const environments = api.useQuery("get", "/v1/environments");
  const environmentOptions = environments.data ?? [];
  const hasSelectedEnvironment = environmentOptions.some(item => item.id === draft.environmentRef);

  function setField<K extends keyof JobDraft>(key: K, value: JobDraft[K]) {
    setDraft(previous => ({ ...previous, [key]: value }));
  }
  function changeInput(index: number, patch: Partial<InputDraft>) {
    setField("inputs", draft.inputs.map((item, i) => i === index ? { ...item, ...patch } : item));
  }
  function changeOutput(index: number, patch: Partial<PortDraft>) {
    setField("outputs", draft.outputs.map((item, i) => i === index ? { ...item, ...patch } : item));
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || initial.error) return;
    try {
      const updatedYaml = updateJobYaml(yaml, draft, job?.id, job ? initial.draft : undefined);
      setLocalError("");
      onSave(updatedYaml);
    } catch (error) {
      setLocalError(error instanceof Error ? error.message : "Unable to update YAML.");
    }
  }

  return (
    <form className="space-y-5 rounded-lg border p-4" onSubmit={submit}>
      <h3 className="font-semibold">{job ? "Edit job" : "Add job"}</h3>
      <datalist id="job-output-options">
        {jobs.flatMap(item => (item.outputs ?? []).map(output => {
          const ref = `${item.id}.${output.name}`;
          return <option key={ref} value={ref} />;
        }))}
      </datalist>
      <fieldset disabled={busy || Boolean(initial.error)} className="space-y-5">
        <div className="grid gap-3 sm:grid-cols-2">
          <Label className="block space-y-2">Job ID
            <Input required disabled={Boolean(job)} value={draft.id} onChange={e => setField("id", e.target.value)} />
          </Label>
          <Label className="block space-y-2">Python script
            <Input required list="registered-scripts" value={draft.scriptName}
              onChange={e => setField("scriptName", e.target.value)} placeholder="script.py" />
            <datalist id="registered-scripts">
              {(scripts.data ?? []).map(script => <option key={script.scriptId} value={script.name} />)}
            </datalist>
          </Label>
          <div className="space-y-2">
            <Label htmlFor="job-environment">Environment</Label>
            <select id="job-environment" className={selectClass} value={draft.environmentRef}
              disabled={environments.isPending || environments.isError}
              onChange={e => setField("environmentRef", e.target.value)}>
              {!environmentOptions.some(item => item.id === "default") &&
                <option value="default">Default</option>}
              {!hasSelectedEnvironment && draft.environmentRef !== "default" &&
                <option value={draft.environmentRef}>{environmentLabel(draft.environmentRef)} (existing reference)</option>}
              {environmentOptions.map(item =>
                <option key={item.id} value={item.id}>
                  {item.name} · Python {item.pythonVersion}
                  {environmentOptions.some(other => other.id !== item.id && other.name === item.name && other.pythonVersion === item.pythonVersion)
                    ? " (" + shortId(item.id) + ")" : ""}
                </option>)}
            </select>
            {environments.isPending && <p className="text-xs text-muted-foreground">Loading environments...</p>}
            {environments.isError && <p className="text-xs text-destructive">Unable to load environments. <button type="button" className="underline" onClick={() => environments.refetch()}>Retry</button></p>}
            <p className="text-xs text-muted-foreground">Create a reusable environment on the Environments page.</p>
          </div>
          <Label className="block space-y-2">Timeout in seconds (optional)
            <Input type="number" min={1} step={1} value={draft.timeout} onChange={e => setField("timeout", e.target.value)} />
          </Label>
        </div>

        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="font-medium">Inputs</h4>
            <Button type="button" size="sm" variant="outline"
              onClick={() => setField("inputs", [...draft.inputs, { name: "", type: "file", required: true, sourceKind: "jobOutput", source: "" }])}>
              <Plus /> Add input
            </Button>
          </div>
          {draft.inputs.map((port, index) => (
            <div key={index} className="space-y-3 rounded-lg border p-3">
              <div className="grid items-start gap-3 sm:grid-cols-[1fr_1fr_auto_auto]">
                <PortFields port={port} onChange={value => changeInput(index, value)} />
                <Button type="button" variant="ghost" size="icon" className="self-end" aria-label="Remove input"
                  onClick={() => setField("inputs", draft.inputs.filter((_, i) => i !== index))}><Trash2 /></Button>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <Label className="block space-y-2">Source kind
                  <select className={selectClass} value={port.sourceKind}
                    onChange={e => changeInput(index, { sourceKind: e.target.value as InputDraft["sourceKind"], source: "" })}>
                    <option value="jobOutput">Job output</option>
                    <option value="literal">Literal (JSON)</option>
                    <option value="variable">Variable</option>
                    <option value="externalFile">External file</option>
                  </select>
                </Label>
                <Label className="block space-y-2">Source
                  <Input required list={port.sourceKind === "jobOutput" ? "job-output-options" : undefined} value={port.source} onChange={e => changeInput(index, { source: e.target.value })}
                    placeholder={{ jobOutput: "jobId.outputName", literal: '"value" or 42', variable: "variable_name", externalFile: "/path/to/file" }[port.sourceKind]} />
                </Label>
              </div>
            </div>
          ))}
        </div>

        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="font-medium">Outputs</h4>
            <Button type="button" size="sm" variant="outline"
              onClick={() => setField("outputs", [...draft.outputs, { name: "", type: "file", required: false }])}>
              <Plus /> Add output
            </Button>
          </div>
          {draft.outputs.map((port, index) => (
            <div key={index} className="grid items-start gap-3 rounded-lg border p-3 sm:grid-cols-[1fr_1fr_auto_auto]">
              <PortFields port={port} onChange={value => changeOutput(index, value)} />
              <Button type="button" variant="ghost" size="icon" className="self-end" aria-label="Remove output"
                onClick={() => setField("outputs", draft.outputs.filter((_, i) => i !== index))}><Trash2 /></Button>
            </div>
          ))}
        </div>
      </fieldset>
      {(localError || error) && <Alert variant="destructive">
        <AlertTitle>Unable to save job</AlertTitle>
        <AlertDescription className="whitespace-pre-wrap">{localError || error}</AlertDescription>
      </Alert>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" disabled={busy} onClick={onCancel}>Cancel</Button>
        <Button type="submit" disabled={busy || Boolean(initial.error)}>
          {busy && <LoaderCircle className="animate-spin" />} Save job
        </Button>
      </div>
    </form>
  );
}
