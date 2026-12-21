import { useState, useRef } from "react";
import type { FormEvent, ChangeEvent } from "react";

import { Link, useNavigate } from "react-router";
import { useQueryClient } from "@tanstack/react-query";

import {
  ArrowLeft,
  LoaderCircle,
  Upload,
} from "lucide-react";

import { api } from "@/api/client";
import { loadWorkflowExample } from "@/lib/workflow-example";
import { getApiErrorMessage } from "@/lib/api-error";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";

import {
  Alert,
  AlertTitle,
  AlertDescription,
} from "@/components/ui/alert";

export default function WorkflowCreate() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [name, setName] = useState("");
  const [yamlText, setYamlText] = useState("");

  const [fileError, setFileError] = useState("");
  const [exampleNote, setExampleNote] = useState("");
  const environments = api.useQuery("get", "/v1/environments");
  const [isReadingFile, setIsReadingFile] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const createWorkflow = api.useMutation(
    "post",
    "/v1/workflows",
    {
      onSuccess: async (workflow) => {
        await queryClient.invalidateQueries({
          queryKey: ["get", "/v1/workflows"],
        });

        navigate(`/workflows/${workflow.id}`);
      },
    }
  );

  const isBusy =
    createWorkflow.isPending || isReadingFile;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (isBusy || !name.trim() || !yamlText.trim()) {
      return;
    }

    createWorkflow.mutate({
      body: {
        name: name.trim(),
        yaml: yamlText,
      },
    });
  }

  function loadExample() {
    const matches = (environments.data ?? []).filter(item => item.name === "analytics");
    const analytics = matches.length === 1 ? matches[0] : undefined;
    const example = loadWorkflowExample(analytics?.id ?? "default");
    setName(example.name);
    setYamlText(example.yaml);
    setExampleNote(analytics
      ? "The example uses the registered analytics environment for total and count."
      : "The example uses the default environment. Choose another environment in Edit job if needed.");
    setFileError("");
    createWorkflow.reset();
  }

  async function handleFileUpload(
    event: ChangeEvent<HTMLInputElement>
  ) {
    const input = event.currentTarget;
    const file = input.files?.[0];

    input.value = "";

    if (!file) {
      return;
    }

    setFileError("");

    if (!/\.(yaml|yml)$/i.test(file.name)) {
      setFileError("Please select a YAML file.");
      return;
    }

    if (file.size > 800_000) {
      setFileError("The selected file is too large.");
      return;
    }

    setIsReadingFile(true);

    try {
      const content = await file.text();

      if (!content.trim()) {
        setFileError("The selected file is empty.");
        return;
      }

      if (content.length > 200_000) {
        setFileError("YAML configuration is too long.");
        return;
      }

      setYamlText(content);
      setExampleNote("");

      if (!name.trim()) {
        setName(
          file.name
            .replace(/\.(yaml|yml)$/i, "")
            .slice(0, 200)
        );
      }

      createWorkflow.reset();
    } catch {
      setFileError("Unable to read the selected file.");
    } finally {
      setIsReadingFile(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <Button
        variant="ghost"
        render={<Link to="/workflows" />}
      >
        <ArrowLeft className="size-4" />
        Back to workflows
      </Button>

      <Card>
        <CardHeader>
          <CardTitle>Create workflow</CardTitle>

          <CardDescription>
            Configure your workflow using YAML.
          </CardDescription>
        </CardHeader>

        <CardContent>
          <form
            onSubmit={handleSubmit}
            className="space-y-6"
          >
            <div className="space-y-2">
              <Label htmlFor="workflow-name">
                Workflow name
              </Label>

              <Input
                id="workflow-name"
                placeholder="Enter workflow name"
                value={name}
                onChange={(event) =>
                  setName(event.target.value)
                }
                required
                maxLength={200}
                disabled={isBusy}
              />
            </div>

            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label htmlFor="workflow-yaml">
                  YAML configuration
                </Label>

                <div className="flex flex-wrap gap-2">
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".yaml,.yml"
                    className="hidden"
                    onChange={handleFileUpload}
                  />

                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      fileInputRef.current?.click()
                    }
                    disabled={isBusy}
                  >
                    {isReadingFile ? (
                      <LoaderCircle className="size-4 animate-spin" />
                    ) : (
                      <Upload className="size-4" />
                    )}

                    Upload YAML
                  </Button>

                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={loadExample}
                    disabled={isBusy || environments.isPending}
                  >
                    Load example
                  </Button>
                </div>
              </div>

              <Textarea
                id="workflow-yaml"
                placeholder="Enter your YAML configuration..."
                value={yamlText}
                onChange={(event) => {
                  setYamlText(event.target.value);
                  setExampleNote("");
                }}
                className="min-h-96 font-mono text-sm"
                spellCheck={false}
                required
                maxLength={200_000}
                disabled={isBusy}
              />

              {exampleNote && (
                <div className="space-y-1 text-sm text-muted-foreground">
                  <p>{exampleNote}</p>
                  <p>Before running, upload prepare.py, total.py, count.py and report.py from examples/reports on the Scripts page.</p>
                </div>
              )}

              {fileError && (
                <Alert variant="destructive">
                  <AlertTitle>
                    Unable to load YAML
                  </AlertTitle>

                  <AlertDescription>
                    {fileError}
                  </AlertDescription>
                </Alert>
              )}
            </div>

            {createWorkflow.isError && (
              <Alert variant="destructive">
                <AlertTitle>
                  Unable to create workflow
                </AlertTitle>

                <AlertDescription className="whitespace-pre-wrap">
                  {getApiErrorMessage(
                    createWorkflow.error
                  )}
                </AlertDescription>
              </Alert>
            )}

            <div className="flex justify-end gap-3">
              <Button
                variant="outline"
                render={<Link to="/workflows" />}
              >
                Cancel
              </Button>

              <Button
                type="submit"
                disabled={
                  isBusy ||
                  !name.trim() ||
                  !yamlText.trim()
                }
              >
                {createWorkflow.isPending && (
                  <LoaderCircle className="size-4 animate-spin" />
                )}

                Create workflow
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}