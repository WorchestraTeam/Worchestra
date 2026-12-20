import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { FileCode, RefreshCw, Upload, LoaderCircle } from "lucide-react";
import { api } from "@/api/client";
import { getApiErrorMessage } from "@/lib/api-error";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from "@/components/ui/table";

export default function Scripts() {
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [entryPoint, setEntryPoint] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [fileError, setFileError] = useState("");
  const [success, setSuccess] = useState("");
  const scripts = api.useQuery("get", "/v1/scripts");
  const details = api.useQuery("get", "/v1/scripts/{scriptName}", {
    params: { path: { scriptName: selected ?? "" } },
  }, { enabled: selected !== null });
  const revisions = api.useQuery("get", "/v1/scripts/{scriptName}/revisions", {
    params: { path: { scriptName: selected ?? "" } },
  }, { enabled: selected !== null });
  const upload = api.useMutation("post", "/v1/scripts", {
    onSuccess: async (script) => {
      setSuccess(`Registered ${script.name}`);
      setSelected(script.name);
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      setName("");
      setEntryPoint("");
      await queryClient.invalidateQueries({ queryKey: ["get", "/v1/scripts"] });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSuccess("");
    setFileError("");
    upload.reset();
    if (!file || !file.name.toLowerCase().endsWith(".py")) {
      setFileError("Select a Python (.py) file.");
      return;
    }
    upload.mutate({
      body: { file: file.name, ...(name.trim() ? { name: name.trim() } : {}),
        ...(entryPoint.trim() ? { entryPoint: entryPoint.trim() } : {}) },
      bodySerializer: () => {
        const form = new FormData();
        form.append("file", file);
        if (name.trim()) form.append("name", name.trim());
        if (entryPoint.trim()) form.append("entryPoint", entryPoint.trim());
        return form;
      },
    });
  }

  const filtered = (scripts.data ?? []).filter(script =>
    script.name.toLowerCase().includes(search.trim().toLowerCase()));
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">All scripts</h2>
        <Button variant="outline" disabled={scripts.isFetching} onClick={() => scripts.refetch()}>
          <RefreshCw /> Refresh
        </Button>
      </div>
      <Card>
        <CardHeader><CardTitle>Upload Python script</CardTitle></CardHeader>
        <CardContent>
          <form className="space-y-4" onSubmit={submit}>
            <fieldset disabled={upload.isPending} className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="script-file">Python file</Label>
                <Input id="script-file" ref={fileInput} type="file" accept=".py"
                  onChange={event => { setFile(event.target.files?.[0] ?? null); setFileError(""); }} />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2"><Label htmlFor="script-name">Name (optional)</Label>
                  <Input id="script-name" value={name} onChange={e => setName(e.target.value)} placeholder="Defaults to filename" /></div>
                <div className="space-y-2"><Label htmlFor="entry-point">Entry point (optional)</Label>
                  <Input id="entry-point" value={entryPoint} onChange={e => setEntryPoint(e.target.value)} /></div>
              </div>
              <Button type="submit" disabled={!file || upload.isPending}>
                {upload.isPending ? <LoaderCircle className="animate-spin" /> : <Upload />} Upload script
              </Button>
            </fieldset>
            {(fileError || upload.isError) && <Alert variant="destructive"><AlertTitle>Upload failed</AlertTitle>
              <AlertDescription>{fileError || getApiErrorMessage(upload.error)}</AlertDescription></Alert>}
            {success && <Alert><AlertDescription>{success}</AlertDescription></Alert>}
          </form>
        </CardContent>
      </Card>
      <Input type="search" aria-label="Search scripts" placeholder="Search scripts..." value={search} onChange={e => setSearch(e.target.value)} className="max-w-sm" />
      {scripts.isPending ? <p className="text-muted-foreground">Loading scripts...</p>
        : scripts.isError ? <Alert variant="destructive"><AlertTitle>Unable to load scripts</AlertTitle><AlertDescription>{getApiErrorMessage(scripts.error)}</AlertDescription></Alert>
        : !filtered.length ? <p className="rounded-lg border border-dashed p-8 text-center text-muted-foreground">{scripts.data?.length ? "No matching scripts" : "No scripts yet"}</p>
        : <div className="rounded-lg border"><Table>
          <TableHeader><TableRow><TableHead>Name</TableHead><TableHead>Revision</TableHead><TableHead>Entry point</TableHead><TableHead /></TableRow></TableHeader>
          <TableBody>{filtered.map(script => <TableRow key={script.scriptId}>
            <TableCell><span className="flex items-center gap-2"><FileCode className="size-4" />{script.name}</span></TableCell>
            <TableCell><Badge variant="secondary">{script.latestRevision ?? "—"}</Badge></TableCell>
            <TableCell>{script.entryPoint ?? "—"}</TableCell>
            <TableCell className="text-right"><Button variant="ghost" onClick={() => setSelected(script.name)}>Details</Button></TableCell>
          </TableRow>)}</TableBody>
        </Table></div>}
      {selected !== null && <Card>
        <CardHeader><div className="flex items-center justify-between"><CardTitle>{selected}</CardTitle><Button variant="ghost" onClick={() => setSelected(null)}>Close</Button></div></CardHeader>
        <CardContent className="space-y-4">
          {details.isPending ? <p>Loading details...</p> : details.isError ? <Alert variant="destructive"><AlertDescription>{getApiErrorMessage(details.error)}</AlertDescription></Alert> : <>
            <p className="break-all text-sm">ID: {details.data?.scriptId}</p>
            <p className="break-all text-sm">Storage: {details.data?.storageRef ?? "—"}</p>
            <p className="text-sm">Entry point: {details.data?.entryPoint ?? "—"}</p>
          </>}
          <h3 className="font-medium">Revision history</h3>
          {revisions.isPending ? <p>Loading revisions...</p> : revisions.isError ? <Alert variant="destructive"><AlertDescription>{getApiErrorMessage(revisions.error)}</AlertDescription></Alert> :
            <Table><TableHeader><TableRow><TableHead>Revision</TableHead><TableHead>Checksum</TableHead></TableRow></TableHeader>
              <TableBody>{(revisions.data ?? []).map(r => <TableRow key={r.id}><TableCell>{r.revision}</TableCell><TableCell className="max-w-xs whitespace-normal break-all font-mono text-xs">{r.checksum}</TableCell></TableRow>)}</TableBody>
            </Table>}
        </CardContent>
      </Card>}
    </div>
  );
}
