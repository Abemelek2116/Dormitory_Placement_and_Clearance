import { useEffect, useState, type FormEvent } from "react";
import { CalendarDays, Plus, RefreshCw } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface AcademicYear {
  id: string;
  name: string;
  start_date: string | null;
  end_date: string | null;
  is_active: boolean;
  created_at: string;
}
interface PageResult<T> { count: number; results: T[]; next: string | null; previous: string | null; }

function message(error: unknown): string {
  return error instanceof ApiError ? error.message : error instanceof Error ? error.message : "The request could not be completed.";
}

export function AcademicYearManager() {
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [name, setName] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function load() {
    setLoading(true); setError("");
    try {
      const result = await apiRequest<PageResult<AcademicYear>>(`${apiEndpoints.academicYears}?page_size=100`);
      setYears(result.results);
    } catch (caught) { setError(message(caught)); }
    finally { setLoading(false); }
  }

  useEffect(() => { void load(); }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const created = await apiRequest<AcademicYear>(apiEndpoints.academicYears, {
        method: "POST",
        json: { name: name.trim(), start_date: startDate || null, end_date: endDate || null, is_active: true },
      });
      setYears((current) => [created, ...current]);
      setName(""); setStartDate(""); setEndDate("");
      setNotice(`Academic year ${created.name} was created.`);
    } catch (caught) { setError(message(caught)); }
    finally { setBusy(false); }
  }

  return <section className="panel admin-panel">
    <div className="panel-heading"><div><p className="eyebrow">PLACEMENT CONFIGURATION</p><h2>Academic years</h2><p className="panel-description">Create the academic-year records that coordinators use for placement runs and transfer history.</p></div><span className="panel-icon"><CalendarDays size={19} /></span></div>
    {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
    {notice && <div className="form-alert form-alert-success" role="status">{notice}</div>}
    <form className="placement-form-grid" onSubmit={(event) => void submit(event)}>
      <label><span className="field-label">Academic-year name</span><input className="text-input" value={name} onChange={(event) => setName(event.target.value)} placeholder="Use the university's approved convention" required maxLength={40} /></label>
      <label><span className="field-label">Start date (optional)</span><input className="text-input" type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label>
      <label><span className="field-label">End date (optional)</span><input className="text-input" type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} min={startDate || undefined} /></label>
      <button className="primary-button placement-form-submit" type="submit" disabled={busy}><Plus size={14} /> {busy ? "Creating…" : "Create academic year"}</button>
    </form>
    <div className="toolbar-row section-toolbar"><div><strong>Academic-year records</strong><small>{years.length} displayed</small></div><button className="secondary-button" type="button" onClick={() => void load()} disabled={loading}><RefreshCw size={13} /> Refresh</button></div>
    {loading ? <div className="empty-panel">Loading academic years…</div> : years.length === 0 ? <div className="empty-panel">No academic years have been configured. Create one using the university-approved naming convention.</div> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Name</th><th>Start</th><th>End</th><th>Status</th></tr></thead><tbody>{years.map((year) => <tr key={year.id}><td><strong>{year.name}</strong></td><td>{year.start_date || "Not set"}</td><td>{year.end_date || "Not set"}</td><td><span className={`status-chip ${year.is_active ? "status-approved" : "status-needs_review"}`}>{year.is_active ? "ACTIVE" : "INACTIVE"}</span></td></tr>)}</tbody></table></div>}
    <p className="fine-print">Academic-year naming and dates are configuration data. Confirm the convention with the university before using real placements.</p>
  </section>;
}
