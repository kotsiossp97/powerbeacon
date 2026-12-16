import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it } from "vitest";
import { getApiErrorMessage } from "./apiError";

const withBody = (data: unknown) =>
  new AxiosError("Request failed", "400", undefined, null, {
    status: 400,
    data,
  } as AxiosResponse);

describe("getApiErrorMessage", () => {
  it("reads `message` from the backend's HTTPException responses", () => {
    expect(
      getApiErrorMessage(
        withBody({ status_code: 409, message: "Duplicate MAC" }),
        "fallback",
      ),
    ).toBe("Duplicate MAC");
  });

  it("joins FastAPI validation errors", () => {
    const body = {
      detail: [
        { loc: ["body", "name"], msg: "Field required" },
        { loc: ["body", "os_type"], msg: "Input should be 'linux'" },
      ],
    };
    expect(getApiErrorMessage(withBody(body), "fallback")).toBe(
      "Field required; Input should be 'linux'",
    );
  });

  it("accepts a plain string detail", () => {
    expect(getApiErrorMessage(withBody({ detail: "Nope" }), "fallback")).toBe(
      "Nope",
    );
  });

  it.each([
    ["a network error", new Error("Network Error")],
    ["no response body", withBody(undefined)],
    ["an HTML error page", withBody("<html>502</html>")],
    ["an empty message", withBody({ message: "  " })],
    ["an empty detail list", withBody({ detail: [] })],
    ["null", null],
  ])("falls back for %s", (_label, err) => {
    expect(getApiErrorMessage(err, "fallback")).toBe("fallback");
  });
});
