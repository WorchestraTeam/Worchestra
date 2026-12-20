import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, RefreshCw, X } from "lucide-react";

import { api } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getApiErrorMessage } from "@/lib/api-error";
import { formatRunTime } from "@/lib/workflow-run";

type Props = {
  jobId: string;
  runId: string;
  active: boolean;
  onClose: () => void;
};

// The Vite proxy uses the same /api base as the typed API client.
// Fetch content separately because file responses are binary, not JSON.
async function getContent(artifactId: string, signal?: AbortSignal): Promise<Response> {
  const response = await fetch(`/api/v1/artifacts/${encodeURIComponent(artifactId)}/content`, { signal });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(error ? getApiErrorMessage(error) : `Unable to retrieve artifact (HTTP ${response.status})`);
  }
  return response;
}

function getFilename(response: Response, fallback: string): string {
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(disposition)?.[1];
  const basic = /filename=(?:"([^"]+)"|([^;]+))/i.exec(disposition);
  let name = (basic?.[1] ?? basic?.[2] ?? fallback).trim();
  if (utf8) {
    try { name = decodeURIComponent(utf8.trim()); } catch { /* use fallback */ }
  }
  return name.replace(/[/\\]/g, "_") || "artifact";
}

function ArtifactDetails({ artifactId }: { artifactId: string }) {
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");
  const metadata = api.useQuery("get", "/v1/artifacts/{artifactId}", {
    params: { path: { artifactId } },
  }, { retry: false });
  const artifact = metadata.data;

  const value = useQuery({
    queryKey: ["artifact-content", artifactId],
    queryFn: async ({ signal }): Promise<unknown> => (await getContent(artifactId, signal)).json(),
    enabled: Boolean(artifact && artifact.kind === "value" && artifact.available !== false),
    retry: false,
  });

  async function download() {
    if (!artifact || downloading) return;
    setDownloading(true);
    setDownloadError("");
    try {
      const response = await getContent(artifactId);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = getFilename(response, artifact.outputName);
      document.body.append(link);
      try { link.click(); } finally {
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch (error) {
      setDownloadError(getApiErrorMessage(error));
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="space-y-3 rounded-md border p-3">
      {metadata.isPending && <p className="text-sm text-muted-foreground">Loading artifact details...</p>}
      {metadata.isError && <Alert variant="destructive">
        <AlertTitle>Unable to load artifact details</AlertTitle>
        <AlertDescription>{getApiErrorMessage(metadata.error)}</AlertDescription>
      </Alert>}
      {artifact && <>
        <h4 className="font-medium break-all">{artifact.outputName}</h4>
        <dl className="grid gap-2 text-sm sm:grid-cols-2">
          <div><dt className="text-muted-foreground">Artifact ID</dt><dd className="break-all font-mono">{artifact.id}</dd></div>
          <div><dt className="text-muted-foreground">Producer run</dt><dd className="break-all font-mono">{artifact.producerRunId}</dd></div>
          <div><dt className="text-muted-foreground">Type</dt><dd>{artifact.kind}</dd></div>
          <div><dt className="text-muted-foreground">Created</dt><dd>{formatRunTime(artifact.createdAt)}</dd></div>
          {artifact.checksum && <div className="sm:col-span-2">
            <dt className="text-muted-foreground">Checksum</dt><dd className="break-all font-mono">{artifact.checksum}</dd>
          </div>}
        </dl>
        {artifact.available === false ? (
          <p className="text-sm text-muted-foreground">Artifact content is no longer available.</p>
        ) : artifact.kind === "file" ? (
          <Button size="sm" variant="outline" disabled={downloading} onClick={download}>
            <Download /> {downloading ? "Downloading..." : "Download file"}
          </Button>
        ) : <>
          {value.isPending && <p className="text-sm text-muted-foreground">Loading value...</p>}
          {value.isError && <Alert variant="destructive">
            <AlertTitle>Unable to load value</AlertTitle>
            <AlertDescription>{getApiErrorMessage(value.error)}</AlertDescription>
          </Alert>}
          {value.isSuccess && <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-md bg-muted p-3 text-sm">{JSON.stringify(value.data, null, 2)}</pre>}
        </>}
        {downloadError && <Alert variant="destructive">
          <AlertTitle>Download failed</AlertTitle>
          <AlertDescription>{downloadError}</AlertDescription>
        </Alert>}
      </>}
    </div>
  );
}

export default function JobArtifacts({ jobId, runId, active, onClose }: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const query = api.useQuery("get", "/v1/job-runs/{runId}/artifacts", {
    params: { path: { runId } },
  }, {
    retry: false,
    refetchInterval: active ? 2000 : false,
  });
  const { refetch } = query;
  // Retrieve any outputs published just before the job became terminal.
  useEffect(() => {
    if (!active) void refetch();
  }, [active, refetch]);

  return (
    <section className="mt-4 space-y-3 rounded-lg border p-4" aria-label={`Artifacts for ${jobId}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold break-all">Artifacts · {jobId}</h3>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" disabled={query.isFetching} onClick={() => query.refetch()}>
            <RefreshCw className={`size-4 ${query.isFetching ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Button size="icon-sm" variant="ghost" aria-label="Close artifacts" onClick={onClose}><X /></Button>
        </div>
      </div>
      {query.isError && <Alert variant="destructive">
        <AlertTitle>Unable to load artifacts</AlertTitle>
        <AlertDescription>{getApiErrorMessage(query.error)}</AlertDescription>
      </Alert>}
      {query.isPending && <p className="text-sm text-muted-foreground">Loading artifacts...</p>}
      {query.data && (query.data.length === 0 ? (
        <p className="text-sm text-muted-foreground">{active ? "No artifacts published yet." : "No artifacts were published."}</p>
      ) : (
        <Table>
          <TableHeader><TableRow>
            <TableHead>Output</TableHead><TableHead>Type</TableHead><TableHead>Availability</TableHead><TableHead />
          </TableRow></TableHeader>
          <TableBody>{query.data.map(artifact => (
            <TableRow key={artifact.id}>
              <TableCell className="font-medium">{artifact.outputName}</TableCell>
              <TableCell>{artifact.kind}</TableCell>
              <TableCell>{artifact.available === false ? "Unavailable" : "Available"}</TableCell>
              <TableCell className="text-right">
                <Button size="sm" variant="outline"
                  onClick={() => setSelectedId(current => current === artifact.id ? null : artifact.id)}>
                  {selectedId === artifact.id ? "Hide details" : "View details"}
                </Button>
              </TableCell>
            </TableRow>
          ))}</TableBody>
        </Table>
      ))}
      {selectedId && query.data?.some(artifact => artifact.id === selectedId) &&
        <ArtifactDetails key={selectedId} artifactId={selectedId} />}
    </section>
  );
}
