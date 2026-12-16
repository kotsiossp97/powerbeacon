import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/auth", () => ({ authApi: { getCurrentUser: vi.fn() } }));
vi.mock("@/api/setup", () => ({ setupApi: { getStatus: vi.fn() } }));
vi.mock("@/api/config", () => ({ configApi: { getOIDC: vi.fn() } }));

import { authApi } from "@/api/auth";
import { configApi } from "@/api/config";
import { setupApi } from "@/api/setup";
import type { User } from "@/types";
import { useAuthStore } from "./useAuth";

const admin: User = {
  id: "1",
  username: "alice",
  role: "admin",
  is_active: true,
};

describe("useAuthStore", () => {
  beforeEach(() => {
    useAuthStore.getState().reset();
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(console, "log").mockImplementation(() => {});
  });

  it("checkSetup stores the backend setup flag", async () => {
    vi.mocked(setupApi.getStatus).mockResolvedValue({
      data: { is_setup_complete: true, user_count: 1 },
    } as never);
    await useAuthStore.getState().checkSetup();
    expect(useAuthStore.getState().isSetupComplete).toBe(true);
  });

  it("checkSetup treats an API failure as not set up", async () => {
    vi.mocked(setupApi.getStatus).mockRejectedValue(new Error("down"));
    await useAuthStore.getState().checkSetup();
    expect(useAuthStore.getState().isSetupComplete).toBe(false);
  });

  it("loadAuthConfig reads the OIDC flag and defaults to false on error", async () => {
    vi.mocked(configApi.getOIDC).mockResolvedValue({
      data: { enabled: true },
    } as never);
    await useAuthStore.getState().loadAuthConfig();
    expect(useAuthStore.getState().oidcEnabled).toBe(true);

    vi.mocked(configApi.getOIDC).mockRejectedValue(new Error("down"));
    await useAuthStore.getState().loadAuthConfig();
    expect(useAuthStore.getState().oidcEnabled).toBe(false);
  });

  it("loadCurrentUser without a token does not call the API", async () => {
    await useAuthStore.getState().loadCurrentUser();
    expect(authApi.getCurrentUser).not.toHaveBeenCalled();
    expect(useAuthStore.getState()).toMatchObject({
      isAuthenticated: false,
      loading: false,
    });
  });

  it("loadCurrentUser with a valid token signs the user in", async () => {
    localStorage.setItem("access_token", "jwt");
    vi.mocked(authApi.getCurrentUser).mockResolvedValue({
      data: admin,
    } as never);
    await useAuthStore.getState().loadCurrentUser();
    expect(useAuthStore.getState()).toMatchObject({
      isAuthenticated: true,
      user: admin,
    });
  });

  it("loadCurrentUser with a rejected token clears it", async () => {
    localStorage.setItem("access_token", "expired");
    vi.mocked(authApi.getCurrentUser).mockRejectedValue(new Error("403"));
    await useAuthStore.getState().loadCurrentUser();
    expect(localStorage.getItem("access_token")).toBeNull();
    expect(useAuthStore.getState().isAuthenticated).toBe(false);
  });

  it("hasPermission follows the signed-in user's role", () => {
    const { hasPermission, setAuthenticated } = useAuthStore.getState();
    expect(hasPermission("view_devices")).toBe(false); // nobody signed in
    setAuthenticated(true, admin);
    expect(useAuthStore.getState().hasPermission("manage_users")).toBe(true);
    expect(useAuthStore.getState().hasPermission("manage_settings")).toBe(
      false,
    );
  });

  it("logout clears the token and user", () => {
    localStorage.setItem("access_token", "jwt");
    useAuthStore.getState().setAuthenticated(true, admin);
    useAuthStore.getState().logout();
    expect(localStorage.getItem("access_token")).toBeNull();
    expect(useAuthStore.getState()).toMatchObject({
      isAuthenticated: false,
      user: null,
    });
  });
});
