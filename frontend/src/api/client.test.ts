import axios, {
  AxiosError,
  type AxiosAdapter,
  type InternalAxiosRequestConfig,
} from "axios";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

// Every request goes through this fake adapter instead of the network.
const adapter = vi.fn<AxiosAdapter>();
axios.defaults.adapter = adapter;

let apiClient: typeof import("./client").apiClient;

beforeAll(async () => {
  ({ apiClient } = await import("./client"));
});

const ok = (config: InternalAxiosRequestConfig) =>
  Promise.resolve({
    data: {},
    status: 200,
    statusText: "OK",
    headers: {},
    config,
  });

const fail = (status: number) => (config: InternalAxiosRequestConfig) =>
  Promise.reject(
    new AxiosError("fail", String(status), config, null, {
      data: { message: "nope" },
      status,
      statusText: "",
      headers: {},
      config,
    }),
  );

describe("apiClient", () => {
  const originalLocation = window.location;

  afterEach(() => {
    adapter.mockReset();
    Object.defineProperty(window, "location", {
      value: originalLocation,
      writable: true,
    });
  });

  const stubLocation = () => {
    const fake = {
      href: "http://localhost/dashboard",
      origin: "http://localhost",
    };
    Object.defineProperty(window, "location", { value: fake, writable: true });
    return fake;
  };

  it("sends the stored token as a bearer header", async () => {
    localStorage.setItem("access_token", "abc");
    adapter.mockImplementation(ok);
    await apiClient.get("/api/devices");
    expect(adapter.mock.calls[0][0].headers.Authorization).toBe("Bearer abc");
  });

  it("sends no auth header when signed out", async () => {
    adapter.mockImplementation(ok);
    await apiClient.get("/api/setup/status");
    expect(adapter.mock.calls[0][0].headers.Authorization).toBeUndefined();
  });

  it("on 401 clears the token and redirects to /login", async () => {
    const location = stubLocation();
    localStorage.setItem("access_token", "expired");
    adapter.mockImplementation(fail(401));
    await expect(apiClient.get("/api/devices")).rejects.toBeInstanceOf(
      AxiosError,
    );
    expect(localStorage.getItem("access_token")).toBeNull();
    expect(location.href).toBe("/login");
  });

  it("does not redirect when the login request itself returns 401", async () => {
    const location = stubLocation();
    adapter.mockImplementation(fail(401));
    await expect(apiClient.post("/api/auth/login", "x")).rejects.toBeInstanceOf(
      AxiosError,
    );
    expect(location.href).toBe("http://localhost/dashboard");
  });

  it("does not sign out on other errors", async () => {
    stubLocation();
    localStorage.setItem("access_token", "abc");
    adapter.mockImplementation(fail(403));
    await expect(apiClient.get("/api/users")).rejects.toBeInstanceOf(
      AxiosError,
    );
    expect(localStorage.getItem("access_token")).toBe("abc");
  });
});
