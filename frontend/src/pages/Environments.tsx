import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { LoaderCircle, Plus, RefreshCw } from "lucide-react";
import { parseDocument } from "yaml";

import { api } from "@/api/client";
import { getApiErrorMessage } from "@/lib/api-error";
import { formatRunTime } from "@/lib/workflow-run";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";

const getExample = (pythonVersion: string) => `name: analytics
pythonVersion: "${pythonVersion}"
requirements:
  - pandas
  - numpy
`;

function parseEnvironment(source: string) {
  const document = parseDocument(source, { version: "1.1" });

  if (document.errors.length) {
    throw new Error(document.errors[0].message);
  }

  const value: unknown = document.toJS();

  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("Environment must be a YAML mapping.");
  }

  const data = value as Record<string, unknown>;

  if (Object.keys(data).some(key => !["name", "pythonVersion", "requirements"].includes(key))) {
    throw new Error("Only name, pythonVersion and requirements are supported.");
  }

  if (typeof data.name !== "string" || !data.name.trim()) {
    throw new Error("Name is required.");
  }

  if (
    typeof data.pythonVersion !== "string" ||
    !/^\d+\.\d+(\.\d+)?$/.test(data.pythonVersion)
  ) {
    throw new Error('Specify the Python version in quotes, e.g. "3.14.3".');
  }

  if (
    !Array.isArray(data.requirements) ||
    !data.requirements.every(
      (item: unknown) => typeof item === "string" && item.trim()
    )
  ) {
    throw new Error("Requirements must be a list of package names, or [] for no packages.");
  }

  return {
    name: data.name.trim(),
    pythonVersion: data.pythonVersion,
    requirements: data.requirements as string[],
  };
}

export default function Environments() {
  const queryClient = useQueryClient();

  const [yaml, setYaml] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [localError, setLocalError] = useState("");
  const [success, setSuccess] = useState("");
  const [copyMessage, setCopyMessage] = useState("");

  const environments = api.useQuery("get", "/v1/environments");

  const defaultPythonVersion = environments.data?.find(
    item => item.id === "default"
  )?.pythonVersion;

  const details = api.useQuery(
    "get",
    "/v1/environments/{environmentId}",
    {
      params: {
        path: {
          environmentId: selected ?? "",
        },
      },
    },
    {
      enabled: selected !== null,
    }
  );

  const create = api.useMutation("post", "/v1/environments", {
    onSuccess: async environment => {
      setSuccess(`Created ${environment.name}.`);
      setSelected(environment.id);
      setYaml("");

      await queryClient.invalidateQueries({
        queryKey: ["get", "/v1/environments"],
      });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (create.isPending) return;

    setLocalError("");
    setSuccess("");
    setCopyMessage("");
    create.reset();

    try {
      create.mutate({
        body: parseEnvironment(yaml),
      });
    } catch (error) {
      setLocalError(getApiErrorMessage(error));
    }
  }

  async function copyId(id: string) {
    try {
      await navigator.clipboard.writeText(id);
      setCopyMessage("Environment ID copied.");
    } catch {
      setCopyMessage(
        "Unable to copy automatically. Select and copy the ID above."
      );
    }
  }

  const filtered = (environments.data ?? []).filter(item =>
    [
      item.name,
      item.id,
      item.pythonVersion,
      ...item.requirements,
    ].some(value =>
      value.toLowerCase().includes(search.trim().toLowerCase())
    )
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">
          All environments
        </h2>

        <Button
          variant="outline"
          disabled={environments.isFetching}
          onClick={() => environments.refetch()}
        >
          <RefreshCw /> Refresh
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Create environment</CardTitle>
        </CardHeader>

        <CardContent>
          <form className="space-y-4" onSubmit={submit}>
            <fieldset
              disabled={create.isPending}
              className="space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label htmlFor="environment-yaml">
                  YAML configuration
                </Label>

                <Button
                  type="button"
                  variant="outline"
                  disabled={!defaultPythonVersion}
                  onClick={() => {
                    if (!defaultPythonVersion) return;

                    setYaml(getExample(defaultPythonVersion));
                    setLocalError("");
                    setSuccess("");
                    create.reset();
                  }}
                >
                  Load example
                </Button>
              </div>

              <Textarea
                id="environment-yaml"
                className="min-h-40 font-mono"
                required
                value={yaml}
                onChange={event => setYaml(event.target.value)}
                placeholder={
                  defaultPythonVersion
                    ? getExample(defaultPythonVersion)
                    : "Enter YAML configuration..."
                }
              />

              <p className="text-xs text-muted-foreground">
                The Python version must be installed on the server.
                Package installation may take a few minutes.
              </p>

              <Button
                type="submit"
                disabled={!yaml.trim() || create.isPending}
              >
                {create.isPending ? (
                  <LoaderCircle className="animate-spin" />
                ) : (
                  <Plus />
                )}

                {create.isPending
                  ? "Creating environment..."
                  : "Create environment"}
              </Button>
            </fieldset>

            {(localError || create.isError) && (
              <Alert variant="destructive">
                <AlertTitle>
                  Unable to create environment
                </AlertTitle>

                <AlertDescription className="whitespace-pre-wrap">
                  {localError || getApiErrorMessage(create.error)}
                </AlertDescription>
              </Alert>
            )}

            {success && (
              <Alert>
                <AlertDescription>{success}</AlertDescription>
              </Alert>
            )}
          </form>
        </CardContent>
      </Card>

      <Input
        type="search"
        aria-label="Search environments"
        placeholder="Search environments..."
        className="max-w-sm"
        value={search}
        onChange={event => setSearch(event.target.value)}
      />

      {environments.isPending ? (
        <p className="text-muted-foreground">
          Loading environments...
        </p>
      ) : environments.isError ? (
        <Alert variant="destructive">
          <AlertTitle>
            Unable to load environments
          </AlertTitle>

          <AlertDescription>
            {getApiErrorMessage(environments.error)}
          </AlertDescription>
        </Alert>
      ) : !filtered.length ? (
        <p className="rounded-lg border border-dashed p-8 text-center text-muted-foreground">
          {environments.data?.length
            ? "No matching environments"
            : "No environments yet"}
        </p>
      ) : (
        <div className="rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Python version</TableHead>
                <TableHead>Requirements</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>

            <TableBody>
              {filtered.map(item => (
                <TableRow key={item.id}>
                  <TableCell className="font-medium">
                    {item.name}
                  </TableCell>

                  <TableCell>
                    {item.pythonVersion}
                  </TableCell>

                  <TableCell className="max-w-md whitespace-normal break-words">
                    {item.requirements.join(", ") || "—"}
                  </TableCell>

                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      onClick={() => {
                        setSelected(item.id);
                        setCopyMessage("");
                      }}
                    >
                      Details
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {selected !== null && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>
                {details.data?.name ?? "Environment details"}
              </CardTitle>

              <Button
                variant="ghost"
                onClick={() => {
                  setSelected(null);
                  setCopyMessage("");
                }}
              >
                Close
              </Button>
            </div>
          </CardHeader>

          <CardContent className="space-y-3 text-sm">
            {details.isPending ? (
              <p>Loading details...</p>
            ) : details.isError ? (
              <Alert variant="destructive">
                <AlertDescription>
                  {getApiErrorMessage(details.error)}
                </AlertDescription>
              </Alert>
            ) : details.data && (
              <>
                <p>
                  Environment ID:{" "}
                  <code className="break-all">
                    {details.data.id}
                  </code>
                </p>

                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => void copyId(selected)}
                >
                  Copy ID
                </Button>

                {copyMessage && (
                  <p
                    role="status"
                    className="text-muted-foreground"
                  >
                    {copyMessage}
                  </p>
                )}

                <p className="text-muted-foreground">
                  Use this ID as environmentRef in workflow YAML.
                </p>

                <p>
                  Python version: {details.data.pythonVersion}
                </p>

                <p>
                  Created: {formatRunTime(details.data.createdAt)}
                </p>

                <h3 className="font-medium">
                  Requirements
                </h3>

                {details.data.requirements.length ? (
                  <ul className="list-disc space-y-1 pl-5">
                    {details.data.requirements.map(
                      (requirement, index) => (
                        <li key={index}>
                          {requirement}
                        </li>
                      )
                    )}
                  </ul>
                ) : (
                  <p className="text-muted-foreground">
                    No additional packages.
                  </p>
                )}
              </>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}