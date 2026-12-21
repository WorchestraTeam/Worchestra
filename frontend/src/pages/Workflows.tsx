import { useState } from "react";

import {
  Workflow,
  RefreshCw,
  LoaderCircle,
  Plus,
  ChevronRight,
  Search,
} from "lucide-react";

import { Link } from "react-router";

import { api } from "@/api/client";
import { dagStatusLabel, workflowLabel } from "@/lib/display";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";

import {
  Alert,
  AlertTitle,
  AlertDescription,
} from "@/components/ui/alert";

import {
  Empty,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
  EmptyDescription,
} from "@/components/ui/empty";

import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export default function Workflows() {
  const [search, setSearch] = useState("");

  const {
    data: workflows,
    isPending,
    isError,
    isFetching,
    refetch,
  } = api.useQuery("get", "/v1/workflows");

  const filteredWorkflows = (workflows ?? []).filter(
    (workflow) =>
      workflowLabel(workflow)
        .toLowerCase()
        .includes(search.trim().toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">
          All workflows
        </h2>

        <div className="flex gap-2">
          <Button
            variant="outline"
            onClick={() => refetch()}
            disabled={isFetching}
          >
            <RefreshCw className="size-4" />
            Refresh
          </Button>

          <Button render={<Link to="/workflows/new" />}>
            <Plus className="size-4" />
            Create workflow
          </Button>
        </div>
      </div>

      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />

        <Input
          placeholder="Search workflows..."
          aria-label="Search workflows"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          className="pl-9"
          type="search"
        />
      </div>

      {isPending ? (
        <div className="flex items-center justify-center gap-2 py-12 text-muted-foreground">
          <LoaderCircle className="size-5 animate-spin" />
          Loading workflows...
        </div>
      ) : isError ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to load workflows</AlertTitle>

          <AlertDescription>
            Check that the backend is running and try again.
          </AlertDescription>
        </Alert>
      ) : !workflows?.length ? (
        <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <Workflow />
            </EmptyMedia>

            <EmptyTitle>No workflows yet</EmptyTitle>

            <EmptyDescription>
              Create a workflow to start orchestrating jobs.
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : !filteredWorkflows.length ? (
        <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <Search />
            </EmptyMedia>

            <EmptyTitle>No matching workflows</EmptyTitle>

            <EmptyDescription>
              Try a different search term.
            </EmptyDescription>
          </EmptyHeader>

          <Button
            variant="outline"
            onClick={() => setSearch("")}
          >
            Clear search
          </Button>
        </Empty>
      ) : (
        <div className="rounded-lg border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Jobs</TableHead>
                <TableHead>Revision</TableHead>
                <TableHead>Status</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>

            <TableBody>
              {filteredWorkflows.map((workflow) => (
                <TableRow key={workflow.id}>
                  <TableCell className="font-medium">
                    <Link
                      to={`/workflows/${workflow.id}`}
                      className="text-primary hover:underline"
                    >
                      {workflowLabel(workflow)}
                    </Link>
                  </TableCell>

                  <TableCell>{workflow.definition?.jobs?.length ?? "—"}</TableCell>
                  <TableCell>{workflow.revision}</TableCell>

                  <TableCell>
                    <Badge variant={workflow.dagStatus === "invalid" ? "destructive" : workflow.dagStatus === "valid" ? "secondary" : "outline"}>
                      {dagStatusLabel(workflow.dagStatus)}
                    </Badge>
                  </TableCell>

                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`View ${workflowLabel(workflow)}`}
                      render={
                        <Link to={`/workflows/${workflow.id}`} />
                      }
                    >
                      <ChevronRight className="size-4" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}