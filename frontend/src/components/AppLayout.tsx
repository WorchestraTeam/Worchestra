import { Outlet, useLocation } from "react-router";

import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar";

import { Separator } from "@/components/ui/separator";
import AppSidebar from "@/components/AppSidebar";

const pageInfo: Record<
  string,
  { title: string; description: string }
> = {
  workflows: {
    title: "Workflows",
    description: "Manage your workflows.",
  },
  jobs: {
    title: "Jobs",
    description: "Configure workflow tasks.",
  },
  scripts: {
    title: "Scripts",
    description: "Manage Python scripts.",
  },
  environments: {
    title: "Environments",
    description: "Manage Python execution environments.",
  },
  runs: {
    title: "Runs",
    description: "Monitor workflow execution.",
  },
};

export default function AppLayout() {
  const { pathname } = useLocation();
  const section = pathname.split("/")[1];

  const page = pageInfo[section] ?? {
    title: "Worchestra",
    description: "Workflow orchestration system.",
  };

  return (
    <SidebarProvider>
      <AppSidebar />

      <SidebarInset>
        <header className="flex h-16 shrink-0 items-center gap-3 border-b px-6">
          <SidebarTrigger />
          <Separator
            orientation="vertical"
            className="h-6"
          />

          <div>
            <h1 className="text-lg font-semibold">
              {page.title}
            </h1>

            <p className="text-sm text-muted-foreground">
              {page.description}
            </p>
          </div>
        </header>

        <div className="min-w-0 flex-1 p-6">
          <Outlet />
        </div>
      </SidebarInset>
    </SidebarProvider>
  );
}