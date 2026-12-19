import { useState } from "react";
import { RefreshCw, X } from "lucide-react";

import { api } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { getApiErrorMessage } from "@/lib/api-error";
import { formatRunTime } from "@/lib/workflow-run";

type Props = {
  jobId: string;
  runId: string;
  onClose: () => void;
};

const PAGE_SIZE = 200;

export default function JobLogs({ jobId, runId, onClose }: Props) {
  // Offsets are byte positions returned by the API, not line numbers.
  const [offsets, setOffsets] = useState([0]);
  const offset = offsets[offsets.length - 1];
  const query = api.useQuery("get", "/v1/job-runs/{runId}/log", {
    params: { path: { runId }, query: { offset, limit: PAGE_SIZE } },
  }, {
    retry: false,
    refetchInterval: query => {
      const page = query.state.data;
      return page && !page.complete && !page.collectionError ? 2000 : false;
    },
  });
  const page = query.data;
  const nextOffset = page?.nextOffset;
  const hasNext = page && nextOffset != null && nextOffset > offset
    && (page.entries.length === PAGE_SIZE || !page.complete);

  return (
    <section className="mt-4 space-y-3 rounded-lg border p-4" aria-label={`Logs for ${jobId}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold break-all">Logs · {jobId}</h3>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" disabled={query.isFetching} onClick={() => query.refetch()}>
            <RefreshCw className={`size-4 ${query.isFetching ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Button size="icon-sm" variant="ghost" aria-label="Close logs" onClick={onClose}><X /></Button>
        </div>
      </div>
      {query.isError && <Alert variant="destructive">
        <AlertTitle>Unable to load logs</AlertTitle>
        <AlertDescription>{getApiErrorMessage(query.error)}</AlertDescription>
      </Alert>}
      {page?.collectionError && <Alert variant="destructive">
        <AlertTitle>Log collection error</AlertTitle>
        <AlertDescription>{page.collectionError}</AlertDescription>
      </Alert>}
      {query.isPending && <p className="text-sm text-muted-foreground">Loading logs...</p>}
      {page && <>
        <div className="text-xs text-muted-foreground">
          {page.complete ? "Log collection finished" : page.collectionError ? "Logs may be incomplete" : "Auto-refreshing every 2 seconds"}
        </div>
        <div className="max-h-96 overflow-auto rounded-md border bg-muted/50 p-3 font-mono text-xs">
          {page.entries.length === 0 ? <p className="text-muted-foreground">No log entries yet.</p> :
            page.entries.map(entry => (
              <div key={entry.offset} className="flex items-start gap-2 py-0.5">
                <span className="shrink-0 text-muted-foreground">{formatRunTime(entry.timestamp)}</span>
                <span className={`shrink-0 w-20 ${entry.stream === "stderr" ? "text-destructive" : "text-muted-foreground"}`}>
                  {entry.stream}
                </span>
                <span className="min-w-0 whitespace-pre-wrap break-words">{entry.message}</span>
              </div>
            ))}
        </div>
        <div className="flex items-center justify-between gap-2">
          <Button size="sm" variant="outline" disabled={offsets.length <= 1 || query.isFetching}
            onClick={() => setOffsets(previous => previous.slice(0, -1))}>Previous</Button>
          <span className="text-xs text-muted-foreground">Page {offsets.length}</span>
          <Button size="sm" variant="outline" disabled={!hasNext || query.isFetching}
            onClick={() => {
              if (nextOffset != null && nextOffset > offset) setOffsets(previous => [...previous, nextOffset]);
            }}>Next</Button>
        </div>
      </>}
    </section>
  );
}
