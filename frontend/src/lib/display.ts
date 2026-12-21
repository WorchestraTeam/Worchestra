export function shortId(id: string) {
  return id.length > 12 ? id.slice(0, 8) + "…" : id;
}

export function workflowLabel(workflow: { id: string; name?: string | null }) {
  return workflow.name?.trim() || "Workflow " + shortId(workflow.id);
}

export function environmentLabel(
  ref: string | null | undefined,
  environments?: { id: string; name: string }[],
) {
  if (!ref) return "Default";
  const environment = environments?.find(item => item.id === ref);
  if (environment) return environment.name;
  if (ref === "default") return "Default";
  // Keep legacy names readable; shorten UUIDs until the name is available.
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(ref)
    ? "Environment " + shortId(ref)
    : ref;
}

export function dagStatusLabel(status?: string) {
  switch (status) {
    case "valid": return "Valid";
    case "invalid": return "Invalid";
    case "notBuilt": return "Not built";
    default: return "Unknown";
  }
}
