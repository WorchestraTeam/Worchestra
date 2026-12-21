import {
  Workflow,
  ListTodo,
  FileCode,
  Layers,
  History,
} from "lucide-react";

import { NavLink, useLocation } from "react-router";

import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar";

const navigation = [
  { title: "Workflows", path: "/workflows", icon: Workflow },
  { title: "Jobs", path: "/jobs", icon: ListTodo },
  { title: "Scripts", path: "/scripts", icon: FileCode },
  { title: "Environments", path: "/environments", icon: Layers },
  { title: "Runs", path: "/runs", icon: History },
];

export default function AppSidebar() {
  const { pathname } = useLocation();

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <div className="flex h-10 items-center gap-3 px-2 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Workflow className="size-5" />
          </div>

          <span className="text-base font-semibold tracking-tight group-data-[collapsible=icon]:hidden">
            Worchestra
          </span>
        </div>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Workspace</SidebarGroupLabel>

          <SidebarMenu>
            {navigation.map(({ title, path, icon: Icon }) => (
              <SidebarMenuItem key={path}>
                <SidebarMenuButton
                  isActive={
                    pathname === path ||
                    pathname.startsWith(`${path}/`)
                  }
                  tooltip={title}
                  render={<NavLink to={path} />}
                >
                  <Icon />
                  <span>{title}</span>
                </SidebarMenuButton>
              </SidebarMenuItem>
            ))}
          </SidebarMenu>
        </SidebarGroup>
      </SidebarContent>
    </Sidebar>
  );
}