export function getApiErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }

  if (typeof error === "object" && error !== null && "message" in error &&
      typeof error.message === "string") {
    const details = "details" in error && Array.isArray(error.details)
      ? error.details.map((item) => [item.field, item.reason].filter(Boolean).join(": ")).filter(Boolean)
      : [];
    return [error.message, ...details].join("\n");
  }

  if (
    typeof error === "object" &&
    error !== null &&
    "detail" in error
  ) {
    const detail = error.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item) => item.msg ?? "Invalid value")
        .join("\n");
    }

    if (
      typeof detail === "object" &&
      detail !== null &&
      "message" in detail
    ) {
      const message = String(detail.message);

      if (
        "line" in detail &&
        "column" in detail &&
        detail.line != null &&
        detail.column != null
      ) {
        return `${message} (line ${detail.line}, column ${detail.column})`;
      }

      return message;
    }
  }

  return "An unexpected error occurred.";
}