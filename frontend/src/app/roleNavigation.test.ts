import { describe, expect, it } from "vitest";
import { getWorkspaceNavigation } from "./roleNavigation";

describe("role workspace navigation", () => {
  it("gives students links only to their own workspace areas", () => {
    const navigation = getWorkspaceNavigation("STUDENT");
    expect(navigation?.items.map((item) => item.target)).toEqual([
      "role-dashboard",
      "student-placement",
      "student-property",
      "student-transfers",
      "student-clearance",
    ]);
  });

  it("gives coordinators report and placement navigation", () => {
    const navigation = getWorkspaceNavigation("COORDINATOR");
    expect(navigation?.items.map((item) => item.target)).toContain("role-placement");
    expect(navigation?.items.map((item) => item.target)).toContain("role-reports");
    expect(navigation?.items.map((item) => item.target)).not.toContain("role-payments");
  });

  it("shows coordinator receipt verification only with the separate permission", () => {
    const navigation = getWorkspaceNavigation("COORDINATOR", true);
    expect(navigation?.items).toContainEqual({
      label: "Receipt verification",
      target: "role-payments",
    });
  });

  it("keeps proctor navigation scoped to assigned-block operations", () => {
    const navigation = getWorkspaceNavigation("PROCTOR", true);
    expect(navigation?.items.map((item) => item.target)).toEqual([
      "role-dashboard",
      "role-dormitories",
      "role-operations",
      "role-reports",
    ]);
    expect(navigation?.items.map((item) => item.target)).not.toContain("role-payments");
  });

  it("does not add a quick-navigation menu for administrators", () => {
    expect(getWorkspaceNavigation("SYSTEM_ADMIN")).toBeNull();
  });
});
