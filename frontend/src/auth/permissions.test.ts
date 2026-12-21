import { describe, expect, it } from "vitest";
import rolePermissions from "./permissions";
import type { Permission, UserRole } from "@/types";

const can = (role: UserRole, permission: Permission) =>
  rolePermissions[role].includes(permission);

describe("rolePermissions", () => {
  it("only superusers can manage settings", () => {
    expect(can("superuser", "manage_settings")).toBe(true);
    expect(can("admin", "manage_settings")).toBe(false);
    expect(can("user", "manage_settings")).toBe(false);
    expect(can("viewer", "manage_settings")).toBe(false);
  });

  it("viewers can only view devices (backend rejects them on wake, agents and users)", () => {
    expect(rolePermissions.viewer).toEqual(["view_devices"]);
  });

  it("regular users can wake but cannot manage users", () => {
    expect(can("user", "wake_device")).toBe(true);
    expect(can("user", "view_agents")).toBe(true);
    expect(can("user", "manage_users")).toBe(false);
  });

  it("each role has a superset of the permissions of the role below it", () => {
    const order: UserRole[] = ["viewer", "user", "admin", "superuser"];
    for (let i = 1; i < order.length; i++) {
      const lower = rolePermissions[order[i - 1]];
      const higher = rolePermissions[order[i]];
      for (const permission of lower) {
        expect(higher, `${order[i]} should have ${permission}`).toContain(
          permission,
        );
      }
    }
  });
});
