import { History } from "lucide-react";

import {
  Empty,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
  EmptyDescription,
} from "@/components/ui/empty";

export default function Runs() {
  return (
    <Empty className="border border-dashed">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <History />
        </EmptyMedia>

        <EmptyTitle>No runs yet</EmptyTitle>

        <EmptyDescription>
          Workflow execution results will appear here.
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}
