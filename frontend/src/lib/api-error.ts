export function getApiErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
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