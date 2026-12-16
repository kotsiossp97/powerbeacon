/**
 * Extract a user-facing message from a failed API call.
 *
 * The backend reports errors in two shapes:
 * - HTTPException (our handler in main.py): `{ status_code, message }`
 * - FastAPI request validation (422):       `{ detail: [{ msg, loc, ... }] }`
 * `detail` as a plain string is also accepted for robustness.
 */
export function getApiErrorMessage(err: unknown, fallback: string): string {
  const data = (err as { response?: { data?: unknown } } | null)?.response
    ?.data;
  if (!data || typeof data !== "object") {
    return fallback;
  }

  const { message, detail } = data as { message?: unknown; detail?: unknown };

  if (typeof message === "string" && message.trim()) {
    return message;
  }
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) =>
        item && typeof item === "object" && "msg" in item
          ? String((item as { msg: unknown }).msg)
          : JSON.stringify(item),
      )
      .join("; ");
  }
  return fallback;
}
