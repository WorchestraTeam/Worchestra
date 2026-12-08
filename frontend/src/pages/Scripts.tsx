import { FileCode } from "lucide-react";

import {
  Empty,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
  EmptyDescription,
} from "@/components/ui/empty";

export default function Scripts() {
  return (
    <Empty className="border border-dashed">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <FileCode />
        </EmptyMedia>

        <EmptyTitle>No scripts yet</EmptyTitle>

        <EmptyDescription>
          Upload Python scripts for execution.
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}
