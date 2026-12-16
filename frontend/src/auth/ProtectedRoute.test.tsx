import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";
import type { User, UserRole } from "@/types";
import { ProtectedRoute } from "./ProtectedRoute";
import { useAuthStore } from "./useAuth";

const userWithRole = (role: UserRole): User => ({
  id: "1",
  username: role,
  role,
  is_active: true,
});

function renderAt(requiredRole?: UserRole) {
  render(
    <MemoryRouter initialEntries={["/secret"]}>
      <Routes>
        <Route
          path="/secret"
          element={
            <ProtectedRoute requiredRole={requiredRole}>
              <p>secret page</p>
            </ProtectedRoute>
          }
        />
        <Route path="/" element={<p>home page</p>} />
        <Route path="/login" element={<p>login page</p>} />
        <Route path="/onboarding" element={<p>onboarding page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("ProtectedRoute", () => {
  beforeEach(() => {
    useAuthStore.getState().reset();
    useAuthStore.setState({ isSetupComplete: true, loading: false });
  });

  it("shows a loading state while auth is resolving", () => {
    useAuthStore.setState({ loading: true });
    renderAt();
    expect(screen.getByText("Loading...")).toBeInTheDocument();
  });

  it("sends users to onboarding before setup is complete", () => {
    useAuthStore.setState({ isSetupComplete: false });
    renderAt();
    expect(screen.getByText("onboarding page")).toBeInTheDocument();
  });

  it("sends anonymous users to login", () => {
    renderAt();
    expect(screen.getByText("login page")).toBeInTheDocument();
  });

  it("renders the page for an authenticated user", () => {
    useAuthStore.setState({
      isAuthenticated: true,
      user: userWithRole("viewer"),
    });
    renderAt();
    expect(screen.getByText("secret page")).toBeInTheDocument();
  });

  it.each([
    ["viewer", "admin", "home page"],
    ["user", "admin", "home page"],
    ["admin", "admin", "secret page"],
    ["superuser", "admin", "secret page"],
    ["admin", "superuser", "home page"],
  ] as const)(
    "a %s visiting a %s-only page sees the %s",
    (role, required, expected) => {
      useAuthStore.setState({
        isAuthenticated: true,
        user: userWithRole(role),
      });
      renderAt(required);
      expect(screen.getByText(expected)).toBeInTheDocument();
    },
  );
});
