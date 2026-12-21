import { isMap, parseDocument } from "yaml";
import reportsYaml from "../../../examples/reports/workflow.yaml?raw";

export function loadWorkflowExample(environmentId: string) {
  const document = parseDocument(reportsYaml);
  const jobs = document.get("jobs");

  // The repository example uses the symbolic name "analytics".
  // The API needs an actual registered ID (or the built-in default).
  if (isMap(jobs)) {
    for (const pair of jobs.items) {
      if (isMap(pair.value) && pair.value.get("environmentRef") === "analytics") {
        pair.value.set("environmentRef", environmentId);
      }
    }
  }

  const name = document.get("name");
  return {
    name: typeof name === "string" ? name : "sales-report",
    yaml: document.toString(),
  };
}
