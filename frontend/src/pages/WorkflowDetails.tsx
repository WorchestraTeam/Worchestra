import { Link, useParams } from "react-router";
import { ArrowLeft, LoaderCircle } from "lucide-react";

import { api } from "@/api/client";
import { getApiErrorMessage } from "@/lib/api-error";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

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
          <div className="flex items-center justify-between">
            <h2 className="text-2xl font-semibold">
              {workflow.name || workflow.id}
            </h2>

            <Badge variant="secondary">
              {workflow.dagStatus ?? "unknown"}
            </Badge>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Workflow details</CardTitle>
              <CardDescription>
                General information about the workflow.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-2">
              <p className="text-sm text-muted-foreground">
                Workflow ID
              </p>

              <p className="break-all font-mono text-sm">
                {workflow.id}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Workflow definition</CardTitle>
            </CardHeader>

            <CardContent>
              <pre className="overflow-auto rounded-lg bg-muted p-4 font-mono text-sm">
                {JSON.stringify(workflow.definition ?? {}, null, 2)}
              </pre>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}