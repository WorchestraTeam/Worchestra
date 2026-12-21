import { useState } from "react";
import { Copy } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function CopyId({ value, label = "ID" }: { value: string; label?: string }) {
  const [feedback, setFeedback] = useState<{ value: string; message: string } | null>(null);

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setFeedback({ value, message: "Copied" });
    } catch {
      setFeedback({ value, message: "Select and copy the ID manually." });
    }
  }

  return <div className="space-y-1">
    <div className="flex flex-wrap items-center gap-2">
      <code className="min-w-0 break-all font-mono text-xs">{value}</code>
      <Button type="button" variant="outline" size="icon-sm" title={`Copy ${label}`}
        aria-label={`Copy ${label}`} onClick={() => void copy()}><Copy /></Button>
    </div>
    {feedback?.value === value && <p role="status" className="text-xs text-muted-foreground">{feedback.message}</p>}
  </div>;
}
