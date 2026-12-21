import { useEffect, useState, type FormEvent } from "react";
import { GraduationCap, Pencil, RefreshCw, Save, Search, X } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface OfficialStudentRecord {
  id: string;
  student_id: string;
  full_name: string;
  gender_value: string;
  department_value: string;
  batch_value: string;
}

interface PageResult<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

interface CorrectionForm {
  full_name: string;
  gender_value: string;
  department_value: string;
  batch_value: string;
  correction_reason: string;
}

const emptyForm: CorrectionForm = {
  full_name: "",
  gender_value: "",
  department_value: "",
  batch_value: "",
  correction_reason: "",
};

export function OfficialStudentRecords() {
  const [records, setRecords] = useState<OfficialStudentRecord[]>([]);
  const [count, setCount] = useState(0);
  const [next, setNext] = useState<string | null>(null);
  const [previous, setPrevious] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [pageUrl, setPageUrl] = useState<string>(apiEndpoints.officialStudents);
  const [editing, setEditing] = useState<OfficialStudentRecord | null>(null);
  const [form, setForm] = useState<CorrectionForm>(emptyForm);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function load(url = pageUrl) {
    setError("");
    try {
      const response = await apiRequest<PageResult<OfficialStudentRecord>>(url);
      setRecords(response.results);
      setCount(response.count);
      setNext(response.next);
      setPrevious(response.previous);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not load official student records.");
    }
  }

  useEffect(() => { void load(pageUrl); }, [pageUrl]);

  function beginCorrection(record: OfficialStudentRecord) {
    setEditing(record);
    setForm({
      full_name: record.full_name,
      gender_value: record.gender_value,
      department_value: record.department_value,
      batch_value: record.batch_value,
      correction_reason: "",
    });
    setError("");
    setMessage("");
  }

  async function saveCorrection(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await apiRequest(`${apiEndpoints.officialStudents}${editing.id}/`, {
        method: "PATCH",
        json: form,
      });
      setMessage(`Official record ${editing.student_id} was corrected. The change was added to the audit history.`);
      setEditing(null);
      setForm(emptyForm);
      await load(pageUrl);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The official record could not be corrected.");
    } finally {
      setBusy(false);
    }
  }

  function applySearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalized = search.trim();
    setActiveQuery(normalized);
    setPageUrl(`${apiEndpoints.officialStudents}${normalized ? `?search=${encodeURIComponent(normalized)}` : ""}`);
  }

  function movePage(url: string | null) {
    if (!url) return;
    const parsed = new URL(url, window.location.origin);
    setPageUrl(`${parsed.pathname}${parsed.search}`);
  }

  return (
    <section className="panel admin-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">AUTHORITATIVE STUDENT DATA</p><h2>Official student records</h2></div>
        <span className="panel-icon"><GraduationCap size={19} /></span>
      </div>
      <div className="toolbar-row">
        <p className="panel-description">Search the imported roster and correct official fields when the university confirms a data error. Student ID is immutable here.</p>
        <span className="status-chip">{count.toLocaleString()} records</span>
      </div>
      <form className="search-form" onSubmit={applySearch}>
        <label className="visually-hidden" htmlFor="official-roster-search">Search official students</label>
        <input id="official-roster-search" className="text-input" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search student ID, name or department" />
        <button className="primary-button" type="submit"><Search size={15} /> Search</button>
        <button className="secondary-button" type="button" onClick={() => { setSearch(""); setActiveQuery(""); setPageUrl(apiEndpoints.officialStudents); }}><RefreshCw size={14} /> Reset</button>
      </form>
      {activeQuery && <p className="fine-print">Search results for “{activeQuery}”.</p>}
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {message && <div className="form-alert form-alert-success" role="status">{message}</div>}
      {records.length === 0 ? <div className="empty-panel">No official student records match this search.</div> : (
        <div className="table-scroll">
          <table className="data-table">
            <thead><tr><th>Student ID</th><th>Official name</th><th>Gender value</th><th>Department</th><th>Batch</th><th>Action</th></tr></thead>
            <tbody>{records.map((record) => (
              <tr key={record.id}>
                <td><strong>{record.student_id}</strong></td>
                <td>{record.full_name}</td>
                <td>{record.gender_value}</td>
                <td>{record.department_value}</td>
                <td>{record.batch_value}</td>
                <td><button className="text-button" type="button" onClick={() => beginCorrection(record)}><Pencil size={13} /> Correct</button></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <div className="pagination-row">
        <span className="muted-copy">Showing {records.length} of {count.toLocaleString()} matching records</span>
        <div className="pagination-actions">
          <button className="secondary-button" type="button" disabled={!previous} onClick={() => movePage(previous)}>Previous</button>
          <button className="secondary-button" type="button" disabled={!next} onClick={() => movePage(next)}>Next</button>
        </div>
      </div>
      {editing && <div className="correction-overlay" role="presentation">
        <form className="correction-dialog" onSubmit={saveCorrection} aria-labelledby="correction-heading">
          <div className="panel-heading"><div><p className="eyebrow">AUDITED ROSTER CORRECTION</p><h2 id="correction-heading">{editing.student_id}</h2></div><button className="icon-button" type="button" aria-label="Close correction" onClick={() => setEditing(null)}><X size={17} /></button></div>
          <p className="panel-description">Only edit this record when the corrected value is confirmed against an authorized university source.</p>
          <div className="field-grid">
            <div><label className="field-label" htmlFor="correct-full-name">Official full name</label><input className="text-input" id="correct-full-name" maxLength={200} required value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} /></div>
            <div><label className="field-label" htmlFor="correct-gender">Official gender value</label><input className="text-input" id="correct-gender" maxLength={80} required value={form.gender_value} onChange={(event) => setForm({ ...form, gender_value: event.target.value })} /></div>
            <div><label className="field-label" htmlFor="correct-department">Official department</label><input className="text-input" id="correct-department" maxLength={150} required value={form.department_value} onChange={(event) => setForm({ ...form, department_value: event.target.value })} /></div>
            <div><label className="field-label" htmlFor="correct-batch">Official batch</label><input className="text-input" id="correct-batch" maxLength={80} required value={form.batch_value} onChange={(event) => setForm({ ...form, batch_value: event.target.value })} /></div>
            <div className="field-full"><label className="field-label" htmlFor="correction-reason">Correction reason (required)</label><textarea className="text-input text-area-input" id="correction-reason" minLength={8} maxLength={500} required value={form.correction_reason} onChange={(event) => setForm({ ...form, correction_reason: event.target.value })} placeholder="Describe the official source or reason for this correction." /></div>
          </div>
          <div className="request-actions"><button className="secondary-button" type="button" onClick={() => setEditing(null)}>Cancel</button><button className="primary-button" type="submit" disabled={busy}>{busy ? "Saving…" : "Save correction"}<Save size={15} /></button></div>
        </form>
      </div>}
    </section>
  );
}
