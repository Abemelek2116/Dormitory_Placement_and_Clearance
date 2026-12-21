import type { UserRole } from "../features/auth/types";
import { getWorkspaceNavigation } from "../app/roleNavigation";

interface RoleQuickNavigationProps {
  role: UserRole;
  canVerifyPayment?: boolean;
}

export function RoleQuickNavigation({ role, canVerifyPayment = false }: RoleQuickNavigationProps) {
  const navigation = getWorkspaceNavigation(role, canVerifyPayment);
  if (!navigation) return null;

  return (
    <nav className="role-quick-nav" aria-label={navigation.ariaLabel}>
      {navigation.items.map((item) => (
        <a key={item.target} href={`#${item.target}`}>
          {item.label}
        </a>
      ))}
    </nav>
  );
}
