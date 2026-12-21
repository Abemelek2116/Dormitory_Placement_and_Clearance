import { useCallback, useEffect, useState } from "react";
import { Activity, BedDouble, Building2, CheckCircle2, Clock3, RefreshCw, Users } from "lucide-react";
import { apiEndpoints } from "../../api/endpoints";
import { ApiError, apiRequest } from "../../api/client";
import type { UserRole } from "../auth/types";

type Metric = { label: string; value: number | string; note?: string; icon?: "users" | "building" | "bed" | "check" | "clock" | "activity" };
type DashboardData = {
  role: UserRole;
  academic_year?: { id: string; name: string } | null;
  message?: string;
  has_student_profile?: boolean;
  totals?: Record<string, number>;
  blocks?: Array<{ id: string; code: string; name: string; rooms?: number; beds: number; occupied: number; available: number; occupancy_percent: number }>;
  clearance?: {
    submitted?: number;
    on_hold?: number;
    approved?: number;
    status?: string;
    hold_reason?: string;
  } | null;
  gender_distribution?: Array<{ value: string; count: number }>;
  pending_transfers?: number;
  recent_runs?: Array<{ id: string; status: string; total_students: number; assigned_count: number; unplaced_count: number; skipped_count: number; created_at: string }>;
  recent_activity?: Array<{ id: string; action: string; entity_type: string; created_at: string; actor__username: string | null }>;
  recent_clearance_activity?: Array<{ id: string; event_type: string; created_at: string; actor__username: string; clearance__assignment__student__official_record__student_id: string }>;
  student?: { student_id: string; full_name: string; department: string; batch: string };
  placement?: { academic_year: string; block_code: string; block_name: string; room_number: string; bed_label: string } | null;
  inventory?: { issued_item_types: number; issued_units: number; returned_units: number; outstanding_units: number };
  unread_notifications?: number;
};

function number(value: number | undefined): string {
  return (value ?? 0).toLocaleString();
}

function iconFor(kind: Metric["icon"]) {
  if (kind === "users") return <Users size={17} />;
  if (kind === "building") return <Building2 size={17} />;
  if (kind === "bed") return <BedDouble size={17} />;
  if (kind === "check") return <CheckCircle2 size={17} />;
  if (kind === "clock") return <Clock3 size={17} />;
  return <Activity size={17} />;
}

export function DashboardWorkspace({ role }: { role: UserRole }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await apiRequest<DashboardData>(apiEndpoints.dashboard);
      setData(result);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Dashboard information could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  if (loading && !data) return <section className="dashboard-workspace"><div className="workspace-panel dashboard-loading">Loading live dashboard information…</div></section>;
  if (error && !data) return <section className="dashboard-workspace"><div className="form-alert form-alert-error" role="alert">{error}<button className="text-button" type="button" onClick={() => void load()}>Try again</button></div></section>;
  if (!data) return null;

  const totals = data.totals ?? {};
  let metrics: Metric[] = [];
  if (role === "SYSTEM_ADMIN") {
    metrics = [
      { label: "Verified student profiles", value: number(totals.students), icon: "users" },
      { label: "Active dormitory blocks", value: number(totals.blocks), icon: "building" },
      { label: "Active physical beds", value: number(totals.beds), icon: "bed" },
      { label: "Available beds", value: number(totals.available_beds), icon: "check" },
      { label: "Pending registration reviews", value: number(totals.pending_registrations), icon: "clock" },
      { label: "Active proctors", value: number(totals.active_proctors), icon: "users" },
    ];
  } else if (role === "COORDINATOR") {
    metrics = [
      { label: "Active student accounts", value: number(totals.students), icon: "users" },
      { label: "Currently placed", value: number(totals.placed), icon: "check" },
      { label: "Awaiting placement", value: number(totals.awaiting_placement), icon: "clock" },
      { label: "Available beds", value: number(totals.available_beds), icon: "bed" },
      { label: "Unplaced in latest run", value: number(totals.unplaced_last_run), icon: "clock" },
      { label: "Pending transfers", value: number(data.pending_transfers), icon: "activity" },
    ];
  } else if (role === "PROCTOR") {
    metrics = [
      { label: "Assigned blocks", value: number(totals.assigned_blocks), icon: "building" },
      { label: "Currently assigned students", value: number(totals.students), icon: "users" },
      { label: "Pending clearances", value: number(totals.pending_clearances), icon: "clock" },
      { label: "Held clearances", value: number(totals.held_clearances), icon: "clock" },
      { label: "Items awaiting return", value: number(totals.items_awaiting_return), icon: "bed" },
      { label: "Damage/missing records", value: number(totals.damage_or_missing_records), icon: "activity" },
    ];
  } else {
    metrics = [
      { label: "Issued item types", value: number(data.inventory?.issued_item_types), icon: "bed" },
      { label: "Units issued", value: number(data.inventory?.issued_units), icon: "building" },
      { label: "Units returned", value: number(data.inventory?.returned_units), icon: "check" },
      { label: "Units outstanding", value: number(data.inventory?.outstanding_units), icon: "clock" },
      { label: "Unread notifications", value: number(data.unread_notifications), icon: "activity" },
    ];
  }

  return (
    <section id="role-dashboard-content" className="dashboard-workspace" aria-label="Role dashboard">
      <div className="dashboard-section-heading">
        <div>
          <p className="eyebrow">LIVE OPERATIONAL OVERVIEW</p>
          <h2>{role === "STUDENT" ? "Your dormitory overview" : "Operational overview"}</h2>
          <p>{data.academic_year?.name ? `Academic year · ${data.academic_year.name}` : "Figures are calculated from the connected database."}</p>
        </div>
        <button className="secondary-button" type="button" onClick={() => void load()} disabled={loading}><RefreshCw size={14} className={loading ? "spin-icon" : ""} /> Refresh</button>
      </div>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {data.message && <div className="form-alert form-alert-info" role="status">{data.message}</div>}
      {role === "STUDENT" && data.student && (
        <div className="dashboard-student-identity">
          <div><small>STUDENT</small><strong>{data.student.full_name}</strong><span>{data.student.student_id} · {data.student.department} · {data.student.batch}</span></div>
          {data.placement ? <div><small>YOUR CURRENT BED</small><strong>{data.placement.block_code} · Room {data.placement.room_number}</strong><span>Bed {data.placement.bed_label} · {data.placement.academic_year}</span></div> : <div><small>PLACEMENT</small><strong>No active placement found</strong><span>Contact the dormitory coordinator for assistance.</span></div>}
        </div>
      )}
      <div className="dashboard-metrics">
        {metrics.map((metric) => <article className="dashboard-metric" key={metric.label}>
          <span className="dashboard-metric-icon">{iconFor(metric.icon)}</span>
          <small>{metric.label}</small>
          <strong>{metric.value}</strong>
        </article>)}
      </div>
      {role !== "STUDENT" && data.clearance && <div className="dashboard-lower-grid">
        <section className="workspace-panel">
          <div className="panel-title-row"><div><p className="eyebrow">CLEARANCE STATUS</p><h3>Requests by status</h3></div></div>
          <div className="dashboard-status-list">
            <div><span className="status-dot status-submitted" />Submitted<strong>{number(data.clearance.submitted)}</strong></div>
            <div><span className="status-dot status-hold" />On hold<strong>{number(data.clearance.on_hold)}</strong></div>
            <div><span className="status-dot status-approved" />Approved<strong>{number(data.clearance.approved)}</strong></div>
          </div>
        </section>
        {role === "SYSTEM_ADMIN" && <section className="workspace-panel">
          <div className="panel-title-row"><div><p className="eyebrow">RECENT SYSTEM ACTIVITY</p><h3>Latest audited actions</h3></div></div>
          {data.recent_activity?.length ? <div className="dashboard-activity-list">{data.recent_activity.map((item) => <div key={item.id}><strong>{item.action.replaceAll(".", " · ")}</strong><small>{item.actor__username ?? "System"} · {new Date(item.created_at).toLocaleString()}</small></div>)}</div> : <p className="muted-empty">No audited activity has been recorded yet.</p>}
        </section>}
      </div>}
      {data.blocks && data.blocks.length > 0 && <section className="workspace-panel dashboard-block-panel">
        <div className="panel-title-row"><div><p className="eyebrow">{role === "PROCTOR" ? "ASSIGNED BLOCKS" : "DORMITORY CAPACITY"}</p><h3>Occupancy by block</h3></div></div>
        <div className="dashboard-block-list">
          {data.blocks.map((block) => <div className="dashboard-block-row" key={block.id}>
            <div className="dashboard-block-name"><strong>{block.code}</strong><span>{block.name}</span></div>
            <div className="dashboard-block-meter"><div><span style={{ width: `${Math.min(100, block.occupancy_percent)}%` }} /></div><small>{block.occupancy_percent}% occupied</small></div>
            <div className="dashboard-block-numbers"><strong>{block.occupied}/{block.beds}</strong><small>{block.available} available</small></div>
          </div>)}
        </div>
      </section>}
      {role === "COORDINATOR" && data.gender_distribution && <section className="workspace-panel">
        <div className="panel-title-row"><div><p className="eyebrow">VERIFIED ROSTER VALUES</p><h3>Gender distribution of current placements</h3></div></div>
        {data.gender_distribution.length ? <div className="dashboard-status-list">{data.gender_distribution.map((item) => <div key={item.value}><span className="status-dot status-approved" />{item.value}<strong>{number(item.count)}</strong></div>)}</div> : <p className="muted-empty">No active placements are recorded for this academic year.</p>}
      </section>}
      {role === "COORDINATOR" && data.recent_runs && <section className="workspace-panel">
        <div className="panel-title-row"><div><p className="eyebrow">PLACEMENT HISTORY</p><h3>Recent placement runs</h3></div></div>
        {data.recent_runs.length ? <div className="dashboard-activity-list">{data.recent_runs.map((run) => <div key={run.id}><strong>{run.status} · {run.assigned_count} assigned</strong><small>{run.unplaced_count} unplaced · {run.skipped_count} skipped · {new Date(run.created_at).toLocaleString()}</small></div>)}</div> : <p className="muted-empty">No placement runs have been recorded yet.</p>}
      </section>}
      {role === "PROCTOR" && data.recent_clearance_activity && <section className="workspace-panel">
        <div className="panel-title-row"><div><p className="eyebrow">BLOCK ACTIVITY</p><h3>Recent clearance events</h3></div></div>
        {data.recent_clearance_activity.length ? <div className="dashboard-activity-list">{data.recent_clearance_activity.map((item) => <div key={item.id}><strong>{item.event_type.replaceAll("_", " ")}</strong><small>{item.clearance__assignment__student__official_record__student_id} · {item.actor__username} · {new Date(item.created_at).toLocaleString()}</small></div>)}</div> : <p className="muted-empty">No clearance activity has been recorded in your assigned blocks.</p>}
      </section>}
      {role === "STUDENT" && data.clearance && <section className="workspace-panel"><div className="panel-title-row"><div><p className="eyebrow">CLEARANCE</p><h3>Your clearance status</h3></div></div><p className="student-dashboard-clearance">{data.clearance.status === "APPROVED" ? "Approved — your clearance slip is available." : data.clearance.status === "ON_HOLD" ? `On hold — ${data.clearance.hold_reason || "Review the remarks in your clearance area."}` : data.clearance.status === "SUBMITTED" ? "Submitted — awaiting proctor review." : "Not requested — submit a clearance request when you are ready."}</p></section>}
    </section>
  );
}
