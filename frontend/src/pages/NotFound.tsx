import { Link } from "react-router";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="flex flex-col items-center gap-4 py-16">
      <h2 className="text-3xl font-semibold">404</h2>

      <p className="text-muted-foreground">
        Page not found.
      </p>

      <Button render={<Link to="/workflows" />}>
        Back to workflows
      </Button>
    </div>
  );
}