import { isMap, isSeq, parseDocument, type YAMLMap, type YAMLSeq } from "yaml";
import type { components } from "@/api/schema";

export type Job = components["schemas"]["JobDefinition"];
type SourceKind = components["schemas"]["InputParameter"]["sourceKind"];

export const artifactTypes = ["file", "int", "str", "float", "bool", "dict"] as const;
export type ArtifactType = components["schemas"]["ArtifactType"];

export type PortDraft = {
  originalName?: string;
  name: string;
  type: ArtifactType;
  required: boolean;
};

export type InputDraft = PortDraft & { sourceKind: SourceKind; source: string };
export type JobDraft = {
  id: string;
  scriptName: string;
  environmentRef: string;
  timeout: string;
  inputs: InputDraft[];
  outputs: PortDraft[];
};

function portType(value: unknown): ArtifactType {
  if (value === undefined) return "file";
  if (artifactTypes.includes(value as ArtifactType)) return value as ArtifactType;
  throw new Error("Unsupported artifact type. Edit this job in YAML.");
}

export function makeJobDraft(job?: Job): JobDraft {
  return {
    id: job?.id ?? "",
    scriptName: job?.scriptName ?? "",
    environmentRef: job?.environmentRef ?? "default",
    timeout: job?.timeoutSeconds?.toString() ?? "",
    inputs: (job?.inputs ?? []).map(port => ({
      originalName: port.name,
      name: port.name,
      type: portType(port.type),
      required: port.required ?? true,
      sourceKind: port.sourceKind,
      source: port.sourceKind === "literal" ? port.sourceValue ?? "null"
        : port.sourceKind === "jobOutput" ? (port.sourceRef ?? "").replace("/", ".")
        : port.sourceRef ?? "",
    })),
    outputs: (job?.outputs ?? []).map(port => ({
      originalName: port.name,
      name: port.name,
      type: portType(port.type),
      required: port.required ?? false,
    })),
  };
}

function checkPorts(ports: PortDraft[], label: string) {
  const names = ports.map(port => port.name.trim());
  if (names.some(name => !/^[\w-]+$/.test(name))) {
    throw new Error(label + " names must contain only letters, digits, underscores or hyphens.");
  }
  if (new Set(names).size !== names.length) throw new Error("Duplicate " + label.toLowerCase() + " names.");
}

function parseLiteral(source: string): unknown {
  try {
    return JSON.parse(source);
  } catch {
    throw new Error('Literal values must be valid JSON (e.g. 42, true, "text", {"key": 1}).');
  }
}

export function updateJobYaml(yaml: string, draft: JobDraft, originalId?: string, originalDraft?: JobDraft): string {
  const id = draft.id.trim();
  if (!id || (originalId === undefined && !/^[\w-]+$/.test(id))) {
    throw new Error("Job ID must contain only letters, digits, underscores or hyphens.");
  }
  if (originalId !== undefined && id !== originalId) {
    throw new Error("Existing job IDs cannot be changed here.");
  }
  if (!draft.scriptName.trim()) throw new Error("Python script is required.");
  const timeout = draft.timeout.trim() ? Number(draft.timeout) : undefined;
  if (timeout !== undefined && (!Number.isSafeInteger(timeout) || timeout < 1)) {
    throw new Error("Timeout must be a positive whole number.");
  }
  checkPorts(draft.inputs, "Input");
  checkPorts(draft.outputs, "Output");

  for (const input of draft.inputs) {
    if (input.sourceKind === "literal") parseLiteral(input.source);
    else if (!input.source.trim()) throw new Error("Each input needs a source.");
    else if (input.sourceKind === "jobOutput" && !/^[^./]+\.[^./]+$/.test(input.source.trim())) {
      throw new Error("Job output must be written as jobId.outputName.");
    }
  }

  const doc = parseDocument(yaml, { version: "1.1" });
  if (doc.errors.length || !isMap(doc.contents)) {
    throw new Error("Cannot edit this YAML. Please fix it in the YAML editor.");
  }
  if (!doc.has("jobs")) doc.set("jobs", doc.createNode({}));
  const jobs = doc.get("jobs");
  if (!isMap(jobs) && !isSeq(jobs)) throw new Error("Jobs must be a YAML mapping or list.");

  const named = isMap(jobs);
  const matches = isMap(jobs) ? (jobs.has(id) ? [jobs.get(id)] : [])
    : jobs.items.filter(item => isMap(item) && item.get("id") === id);

  if (originalId === undefined && matches.length) throw new Error("This job ID already exists.");
  if (originalId !== undefined && matches.length !== 1) throw new Error("Cannot identify this job uniquely.");

  const candidate = matches[0] ?? doc.createNode({});
  if (!isMap(candidate)) throw new Error("Job must be a YAML mapping.");
  const job: YAMLMap = candidate;
  if (!named) job.set("id", id);

  function setField(engineKey: string, apiKey: string, value: string | number | undefined) {
    const key = named && !job.has(apiKey) ? engineKey : apiKey;
    job.delete(key === engineKey ? apiKey : engineKey);
    if (value === undefined || value === "") job.delete(key);
    else job.set(key, value);
  }
  setField("src", "scriptName", draft.scriptName.trim());
  // Preserve a legacy virtualenv reference while editing unrelated fields.
  // New or changed references use the managed environment ID.
  if (!originalDraft || draft.environmentRef !== originalDraft.environmentRef) {
    job.delete("virtualenv");
    if (draft.environmentRef.trim()) job.set("environmentRef", draft.environmentRef.trim());
    else job.delete("environmentRef");
  }
  setField("timeout", "timeoutSeconds", timeout);

  function writePorts(field: "inputs" | "outputs", ports: (InputDraft | PortDraft)[]) {
    const existing = job.get(field);
    if (existing !== undefined && !isMap(existing) && !isSeq(existing)) {
      throw new Error("Unsupported YAML port collection. Edit it in YAML.");
    }
    const useMapping = isMap(existing) || (existing === undefined && named);
    if (!ports.length && existing === undefined) return;

    const collection: YAMLMap | YAMLSeq = useMapping ? doc.createNode({}) as YAMLMap : doc.createNode([]) as YAMLSeq;
    if (existing) {
      collection.comment = existing.comment;
      collection.commentBefore = existing.commentBefore;
    }

    for (const port of ports) {
      const previous = port.originalName === undefined ? undefined
        : isMap(existing) ? existing.get(port.originalName)
        : isSeq(existing) ? existing.items.find(item => isMap(item) && item.get("name") === port.originalName)
        : undefined;
      const node = previous ?? doc.createNode({});
      if (!isMap(node)) throw new Error("Unsupported YAML port.");
      if (!useMapping) node.set("name", port.name.trim());
      node.set("type", port.type);
      node.set("required", port.required);

      if ("sourceKind" in port) {
        for (const key of ["sourceKind", "sourceRef", "sourceValue", "job.output", "var_name", "const", "path"]) node.delete(key);
        if (useMapping) {
          const key = { literal: "const", variable: "var_name", externalFile: "path", jobOutput: "job.output" }[port.sourceKind];
          node.set(key, port.sourceKind === "literal" ? doc.createNode(parseLiteral(port.source)) : port.source.trim());
        } else {
          node.set("sourceKind", port.sourceKind);
          node.set(port.sourceKind === "literal" ? "sourceValue" : "sourceRef",
            port.sourceKind === "literal" ? JSON.stringify(parseLiteral(port.source)) : port.source.trim());
        }
      }
      if (isMap(collection)) collection.set(port.name.trim(), node);
      else collection.add(node);
    }
    job.set(field, collection);
  }

  if (!originalDraft || JSON.stringify(draft.inputs) !== JSON.stringify(originalDraft.inputs)) {
    writePorts("inputs", draft.inputs);
  }
  if (!originalDraft || JSON.stringify(draft.outputs) !== JSON.stringify(originalDraft.outputs)) {
    writePorts("outputs", draft.outputs);
  }
  if (originalId === undefined) {
    if (isMap(jobs)) jobs.set(id, job);
    else jobs.add(job);
  }

  return doc.toString();
}
