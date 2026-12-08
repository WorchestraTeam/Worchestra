import { ListTodo } from "lucide-react";

import {
  Empty,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
  EmptyDescription,
} from "@/components/ui/empty";

export default function Jobs() {
  return (
    <Empty className="border border-dashed">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <ListTodo />
        </EmptyMedia>

        <EmptyTitle>No jobs yet</EmptyTitle>

        <EmptyDescription>
          Configure jobs for your workflows.
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}
