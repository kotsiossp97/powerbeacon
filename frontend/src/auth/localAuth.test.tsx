import { act, renderHook } from "@testing-library/react";
import { AxiosError, type AxiosResponse } from "axios";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

const navigate = vi.fn();
vi.mock("react-router", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router")>()),
  useNavigate: () => navigate,
}));
vi.mock("@/api/auth", () => ({
  authApi: { login: vi.fn(), getCurrentUser: vi.fn() },
}));

import { authApi } from "@/api/auth";
import { useLocalAuth } from "./localAuth";
import { useAuthStore } from "./useAuth";

const wrapper = ({ children }: { children: ReactNode }) => (
  <MemoryRouter>{children}</MemoryRouter>
);

/** Build the error axios produces for a backend HTTPException. */
function backendError(status: number, body: unknown) {
  return new AxiosError("Request failed", String(status), undefined, null, {
    status,
    data: body,
  } as AxiosResponse);
}

describe("useLocalAuth", () => {
  beforeEach(() => {
    navigate.mockReset();
    useAuthStore.getState().reset();
  });

  it("stores the token, loads the user and navigates home", async () => {
    vi.mocked(authApi.login).mockResolvedValue({
      data: { access_token: "jwt" },
    } as never);
    vi.mocked(authApi.getCurrentUser).mockResolvedValue({
      data: { id: "1", username: "alice", role: "admin", is_active: true },
    } as never);

    const { result } = renderHook(() => useLocalAuth(), { wrapper });
    let ok = false;
    await act(async () => {
      ok = await result.current.login("alice", "pw");
    });

    expect(ok).toBe(true);
    expect(localStorage.getItem("access_token")).toBe("jwt");
    expect(useAuthStore.getState().user?.username).toBe("alice");
    expect(navigate).toHaveBeenCalledWith("/");
    expect(result.current.loading).toBe(false);
  });

  it("falls back to a generic message for unknown errors", async () => {
    vi.mocked(authApi.login).mockRejectedValue(new Error("network down"));
    const { result } = renderHook(() => useLocalAuth(), { wrapper });
    await act(async () => {
      await result.current.login("alice", "pw");
    });
    expect(result.current.error).toBe("Login failed");
    expect(localStorage.getItem("access_token")).toBeNull();
  });

  // The backend's HTTPException handler returns {"status_code", "message"}.
  it("shows the backend's error message on bad credentials", async () => {
    vi.mocked(authApi.login).mockRejectedValue(
      backendError(401, {
        status_code: 401,
        message: "Incorrect email or password",
      }),
    );
    const { result } = renderHook(() => useLocalAuth(), { wrapper });
    await act(async () => {
      await result.current.login("alice", "wrong");
    });
    expect(result.current.error).toBe("Incorrect email or password");
  });

  it("logout clears the token and navigates to /login", () => {
    localStorage.setItem("access_token", "jwt");
    const { result } = renderHook(() => useLocalAuth(), { wrapper });
    act(() => result.current.logout());
    expect(localStorage.getItem("access_token")).toBeNull();
    expect(navigate).toHaveBeenCalledWith("/login");
  });
});
