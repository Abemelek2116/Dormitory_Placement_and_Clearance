import type { UserRole } from "../features/auth/types";

export interface WorkspaceNavigationItem {
  label: string;
  target: string;
}

export interface WorkspaceNavigation {
  ariaLabel: string;
  items: WorkspaceNavigationItem[];
}

const studentNavigation: WorkspaceNavigation = {
  ariaLabel: "Student workspace navigation",
  items: [
    { label: "Overview", target: "role-dashboard" },
    { label: "My room", target: "student-placement" },
    { label: "Property", target: "student-property" },
    { label: "Transfers", target: "student-transfers" },
    { label: "Clearance", target: "student-clearance" },
  ],
};

const coordinatorNavigation: WorkspaceNavigation = {
  ariaLabel: "Coordinator workspace navigation",
  items: [
    { label: "Overview", target: "role-dashboard" },
    { label: "Dormitories", target: "role-dormitories" },
    { label: "Placement and transfers", target: "role-placement" },
    { label: "Reports", target: "role-reports" },
  ],
};

const proctorNavigation: WorkspaceNavigation = {
  ariaLabel: "Proctor workspace navigation",
  items: [
    { label: "Overview", target: "role-dashboard" },
    { label: "Assigned blocks", target: "role-dormitories" },
    { label: "Inventory and clearance", target: "role-operations" },
    { label: "Reports", target: "role-reports" },
  ],
};

/**
 * Navigation is presentation-only. Every linked view and API action still has
 * independent server-side authorization.
 */
export function getWorkspaceNavigation(
  role: UserRole,
  canVerifyPayment = false,
): WorkspaceNavigation | null {
  if (role === "STUDENT") return studentNavigation;
  if (role === "PROCTOR") return proctorNavigation;
  if (role === "COORDINATOR") {
    return {
      ...coordinatorNavigation,
      items: canVerifyPayment
        ? [...coordinatorNavigation.items, { label: "Receipt verification", target: "role-payments" }]
        : coordinatorNavigation.items,
    };
  }
  return null;
}
