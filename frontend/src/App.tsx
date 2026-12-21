import { useEffect, useState } from "react";
import { ArrowRight, Building2, CircleDot, LogOut, ShieldCheck, Users, FileSpreadsheet, ClipboardCheck, GraduationCap, PackageCheck, Receipt, Activity } from "lucide-react";

import { ApiError } from "./api/client";
import { LoginForm } from "./features/auth/LoginForm";
import { RegistrationForm } from "./features/auth/RegistrationForm";
import { RegistrationStatus } from "./features/auth/RegistrationStatus";
import { getCurrentUser, logout } from "./features/auth/api";
import type { AuthUser, RegistrationResponse, UserRole } from "./features/auth/types";
import { RosterImportPanel } from "./features/admin/RosterImportPanel";
import { RegistrationReview } from "./features/admin/RegistrationReview";
import { StaffAccounts } from "./features/admin/StaffAccounts";
import { OfficialStudentRecords } from "./features/admin/OfficialStudentRecords";
import { AuditEvents } from "./features/admin/AuditEvents";
import { StudentHome } from "./features/student/StudentHome";
import { PasswordChange } from "./features/auth/PasswordChange";
import { DormitoryManagement } from "./features/admin/DormitoryManagement";
import { DormitoryOverview } from "./features/admin/DormitoryOverview";
import { AcademicYearManager } from "./features/admin/AcademicYearManager";
import { PlacementWorkspace } from "./features/coordinator/PlacementWorkspace";
import { ClearanceConfiguration } from "./features/admin/ClearanceConfiguration";
import { ProctorWorkspace } from "./features/proctor/ProctorWorkspace";
import { PaymentVerifier } from "./features/clearance/PaymentVerifier";

import { HealthCard } from "./components/HealthCard";
import { DashboardWorkspace } from "./features/dashboard/DashboardWorkspace";
import { ReportsWorkspace } from "./features/reports/ReportsWorkspace";
import { NotificationCenter } from "./features/notifications/NotificationCenter";
import { RoleQuickNavigation } from "./components/RoleQuickNavigation";

type AuthMode = "login" | "register" | "status";
type AdminSection = "overview" | "roster" | "students" | "registrations" | "staff" | "dormitories" | "academic-years" | "inventory-clearance" | "receipt-verification" | "reports" | "audit";

const roleLabels: Record<UserRole, string> = {
  SYSTEM_ADMIN: "System Administrator",
  COORDINATOR: "Dormitory Coordinator",
  PROCTOR: "Block Proctor",
  STUDENT: "Student",
};

export default function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [statusReference, setStatusReference] = useState("");
  const [adminSection, setAdminSection] = useState<AdminSection>("overview");
  const [booting, setBooting] = useState(true);
  const [bootError, setBootError] = useState("");
  const [logoutBusy, setLogoutBusy] = useState(false);
  const [showPasswordChange, setShowPasswordChange] = useState(false);
  const [accountNotice, setAccountNotice] = useState("");

  useEffect(() => {
    getCurrentUser()
      .then(setUser)
      .catch((caught: unknown) => {
        if (caught instanceof ApiError && (caught.status === 401 || caught.status === 403)) {
          setUser(null);
          return;
        }
        setBootError(caught instanceof Error ? caught.message : "The application could not contact the API.");
      })
      .finally(() => setBooting(false));
  }, []);

  async function handleLogout() {
    setLogoutBusy(true);
    try {
      await logout();
      setUser(null);
      setAuthMode("login");
      setAdminSection("overview");
    } catch (caught) {
      setBootError(caught instanceof Error ? caught.message : "Logout failed.");
    } finally {
      setLogoutBusy(false);
    }
  }

  function handleRegistrationSubmitted(result: RegistrationResponse) {
    setStatusReference(result.reference);
    setAuthMode("status");
  }

  if (booting) return <main className="app-shell boot-screen"><span className="brand-mark"><Building2 size={22} /></span><p>Connecting to Adigrat University services…</p></main>;

  if (!user) {
    return (
      <main className="app-shell">
        <a className="skip-link" href="#auth-content">Skip to main content</a>
        <header className="topbar">
          <a className="brand" href="/" aria-label="Adigrat University Dormitory Management home"><span className="brand-mark"><Building2 size={21} /></span><span className="brand-text"><strong>ADIGRAT UNIVERSITY</strong><small>DORMITORY MANAGEMENT</small></span></a>
          <div className="topbar-meta"><span className="environment-pill"><CircleDot size={11} /> Local demonstration</span></div>
        </header>
        <section id="auth-content" className="auth-layout">
          <div className="auth-brand-panel">
            <p className="eyebrow"><span className="eyebrow-line" /> DIGITAL CAMPUS SERVICES</p>
            <h1>One campus.<br /><span>One connected</span> system.</h1>
            <p className="hero-description">A secure space for verified student accounts and coordinated dormitory services.</p>
            <div className="auth-benefits"><span><ShieldCheck size={15} /> Role-aware access</span><span><Users size={15} /> Verified university records</span><span><FileSpreadsheet size={15} /> Traceable operations</span></div>
            <div className="auth-emblem"><div className="emblem-ring ring-outer" /><div className="emblem-ring ring-inner" /><ShieldCheck size={40} strokeWidth={1.2} /><small>ADIGRAT · DIGITAL SERVICES</small></div>
          </div>
          <section className="auth-card">
            {authMode === "login" && <LoginForm onAuthenticated={setUser} onRegister={() => setAuthMode("register")} onCheckStatus={() => setAuthMode("status")} />}
            {authMode === "register" && <RegistrationForm onSubmitted={handleRegistrationSubmitted} onBack={() => setAuthMode("login")} />}
            {authMode === "status" && <RegistrationStatus initialReference={statusReference} onBack={() => setAuthMode("login")} />}
            {bootError && <div className="form-alert form-alert-error" role="alert">{bootError}</div>}
          </section>
        </section>
        <div className="auth-health"><HealthCard /></div>
        <footer className="footer"><span>ADIGRAT UNIVERSITY · INFORMATION TECHNOLOGY</span><span>SECURE LOCAL ACCESS <b>•</b> 0.2.0</span></footer>
      </main>
    );
  }

  return (
    <main className="app-shell app-shell-authenticated">
      <a className="skip-link" href="#workspace-heading">Skip to main content</a>
      <header className="topbar">
        <a className="brand" href="/" aria-label="Adigrat University Dormitory Management home"><span className="brand-mark"><Building2 size={21} /></span><span className="brand-text"><strong>ADIGRAT UNIVERSITY</strong><small>DORMITORY MANAGEMENT</small></span></a>
        <div className="topbar-meta">{!logoutBusy && <NotificationCenter />}<span className="role-pill">{roleLabels[user.role]}</span><span className="user-label">{user.display_name}</span><button className="secondary-button logout-button" type="button" onClick={() => { setShowPasswordChange((open) => !open); setAccountNotice(""); }}>{showPasswordChange ? "Close" : "Password"}</button><button className="secondary-button logout-button" type="button" onClick={() => void handleLogout()} disabled={logoutBusy}><LogOut size={14} /> {logoutBusy ? "Signing out…" : "Sign out"}</button></div>
      </header>
      <section id="workspace-heading" className="workspace-heading">
        <div><p className="eyebrow">SECURE CAMPUS WORKSPACE</p><h1>{user.role === "STUDENT" ? "Your student space." : `Welcome, ${user.display_name}.`}</h1><p className="hero-description">{roleLabels[user.role]} · authenticated session</p></div>
        <span className="workspace-mark"><ShieldCheck size={27} /></span>
      </section>

      {showPasswordChange && <PasswordChange onCancel={() => setShowPasswordChange(false)} onComplete={() => { setShowPasswordChange(false); setAccountNotice("Your password was changed successfully."); }} />}
      {accountNotice && <div className="form-alert form-alert-success" role="status">{accountNotice}</div>}

      {user.role === "SYSTEM_ADMIN" && <>
        <nav className="admin-tabs" aria-label="Administrator sections">
          <button type="button" aria-pressed={adminSection === "overview"} className={adminSection === "overview" ? "active" : ""} onClick={() => setAdminSection("overview")}><ShieldCheck size={15} /> Overview</button>
          <button type="button" aria-pressed={adminSection === "roster"} className={adminSection === "roster" ? "active" : ""} onClick={() => setAdminSection("roster")}><FileSpreadsheet size={15} /> Roster import</button>
          <button type="button" aria-pressed={adminSection === "students"} className={adminSection === "students" ? "active" : ""} onClick={() => setAdminSection("students")}><GraduationCap size={15} /> Official students</button>
          <button type="button" aria-pressed={adminSection === "registrations"} className={adminSection === "registrations" ? "active" : ""} onClick={() => setAdminSection("registrations")}><ClipboardCheck size={15} /> Registration review</button>
          <button type="button" aria-pressed={adminSection === "staff"} className={adminSection === "staff" ? "active" : ""} onClick={() => setAdminSection("staff")}><Users size={15} /> Staff accounts</button>
          <button type="button" aria-pressed={adminSection === "dormitories"} className={adminSection === "dormitories" ? "active" : ""} onClick={() => setAdminSection("dormitories")}><Building2 size={15} /> Dormitories</button>
          <button type="button" aria-pressed={adminSection === "academic-years"} className={adminSection === "academic-years" ? "active" : ""} onClick={() => setAdminSection("academic-years")}><ClipboardCheck size={15} /> Academic years</button>
          <button type="button" aria-pressed={adminSection === "inventory-clearance"} className={adminSection === "inventory-clearance" ? "active" : ""} onClick={() => setAdminSection("inventory-clearance")}><PackageCheck size={15} /> Inventory & clearance</button>
          {user.can_verify_payment && <button type="button" aria-pressed={adminSection === "receipt-verification"} className={adminSection === "receipt-verification" ? "active" : ""} onClick={() => setAdminSection("receipt-verification")}><Receipt size={15} /> Receipt verification</button>}
          <button type="button" aria-pressed={adminSection === "reports"} className={adminSection === "reports" ? "active" : ""} onClick={() => setAdminSection("reports")}><Activity size={15} /> Reports</button>
          <button type="button" aria-pressed={adminSection === "audit"} className={adminSection === "audit" ? "active" : ""} onClick={() => setAdminSection("audit")}><ClipboardCheck size={15} /> Activity</button>
        </nav>
        {adminSection === "overview" && <><DashboardWorkspace role={user.role} /><section className="admin-overview-grid"><div className="panel"><p className="eyebrow">SYSTEM ADMINISTRATION</p><h2>University dormitory operations</h2><p className="panel-description">Manage verified student records, staff access, dormitory structure, individual beds, and academic-year configuration. Operational totals are loaded from the connected database.</p><button className="text-button action-link" type="button" onClick={() => setAdminSection("roster")}>Open roster import <ArrowRight size={14} /></button></div><HealthCard /></section></>}
        {adminSection === "roster" && <RosterImportPanel />}
        {adminSection === "students" && <OfficialStudentRecords />}
        {adminSection === "registrations" && <RegistrationReview />}
        {adminSection === "staff" && <StaffAccounts />}
        {adminSection === "dormitories" && <DormitoryManagement />}
        {adminSection === "academic-years" && <AcademicYearManager />}
        {adminSection === "inventory-clearance" && <ClearanceConfiguration />}
        {adminSection === "receipt-verification" && user.can_verify_payment && <PaymentVerifier />}
        {adminSection === "reports" && <ReportsWorkspace role={user.role} />}
        {adminSection === "audit" && <AuditEvents />}
      </>}

      {user.role === "STUDENT" && <>
        <RoleQuickNavigation role={user.role} />
        <div id="role-dashboard" className="role-section-anchor"><DashboardWorkspace role={user.role} /></div>
        <StudentHome />
      </>}
      {user.role === "COORDINATOR" && <>
        <RoleQuickNavigation role={user.role} canVerifyPayment={user.can_verify_payment} />
        <div id="role-dashboard" className="role-section-anchor"><DashboardWorkspace role={user.role} /></div>
        <div id="role-dormitories" className="role-section-anchor"><DormitoryOverview heading="Campus dormitory availability" /></div>
        <div id="role-placement" className="role-section-anchor"><PlacementWorkspace /></div>
        <div id="role-reports" className="role-section-anchor"><ReportsWorkspace role={user.role} /></div>
        {user.can_verify_payment && <div id="role-payments" className="role-section-anchor"><PaymentVerifier /></div>}
      </>}
      {user.role === "PROCTOR" && <>
        <RoleQuickNavigation role={user.role} />
        <div id="role-dashboard" className="role-section-anchor"><DashboardWorkspace role={user.role} /></div>
        <div id="role-dormitories" className="role-section-anchor"><DormitoryOverview heading="My assigned dormitory blocks" /></div>
        <div id="role-operations" className="role-section-anchor"><ProctorWorkspace user={user} /></div>
        <div id="role-reports" className="role-section-anchor"><ReportsWorkspace role={user.role} /></div>
      </>}

      <footer className="footer"><span>ADIGRAT UNIVERSITY · INFORMATION TECHNOLOGY</span><span>IMPLEMENTATION · MILESTONE G <b>•</b> 0.7.0</span></footer>
    </main>
  );
}
