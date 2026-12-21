import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Download, Filter, Printer, RefreshCw, Search } from "lucide-react";
import { apiRequest } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";
import type { UserRole } from "../auth/types";

type ReportKind = "occupancy" | "placements" | "clearance";
type ReportRow = Record<string, string | number | null | undefined>;
type PageResult = { count: number; next: string | null; previous: string | null; results: ReportRow[] };
type AcademicYearOption = { id: string; name: string };
type BlockOption = { id: string; code: string; name: string };

const endpoints: Record<ReportKind, string> = {
  occupancy: apiEndpoints.occupancyReport,
  placements: apiEndpoints.placementReport,
  clearance: apiEndpoints.clearanceReport,
};

function formatDate(value: unknown): string {
  if (!value || typeof value !== "string") return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export function ReportsWorkspace({ role }: { role: UserRole }) {
  const [kind, setKind] = useState<ReportKind>("occupancy");
  const [occupancyLevel, setOccupancyLevel] = useState<"blocks" | "rooms">("blocks");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [ordering, setOrdering] = useState("");
  const [academicYear, setAcademicYear] = useState("");
  const [block, setBlock] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [pageNumber, setPageNumber] = useState(1);
  const [result, setResult] = useState<PageResult>({ count: 0, next: null, previous: null, results: [] });
  const [years, setYears] = useState<AcademicYearOption[]>([]);
  const [blocks, setBlocks] = useState<BlockOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    void Promise.all([
      apiRequest<{ results: AcademicYearOption[] }>(apiEndpoints.academicYears).then((data) => setYears(data.results)).catch(() => setYears([])),
      apiRequest<{ results: BlockOption[] }>(apiEndpoints.dormitoryBlocks).then((data) => setBlocks(data.results)).catch(() => setBlocks([])),
    ]);
  }, []);

  const queryString = useMemo(() => {
    const query = new URLSearchParams();
    query.set("page", String(pageNumber));
    query.set("page_size", "20");
    if (search) query.set("search", search);
    if (kind === "occupancy") query.set("level", occupancyLevel);
    if (academicYear) query.set("academic_year", academicYear);
    if (block) query.set("block", block);
    if (statusFilter) query.set("status", statusFilter);
    if (ordering) query.set("ordering", ordering);
    if (kind === "clearance" && fromDate) query.set("from_date", fromDate);
    if (kind === "clearance" && toDate) query.set("to_date", toDate);
    return query.toString();
  }, [pageNumber, search, academicYear, block, statusFilter, ordering, kind, fromDate, toDate, occupancyLevel]);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await apiRequest<PageResult>(`${endpoints[kind]}?${queryString}`);
      setResult(response);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The report could not be loaded.");
      setResult({ count: 0, next: null, previous: null, results: [] });
    } finally { setLoading(false); }
  }, [kind, queryString]);

  useEffect(() => { void load(); }, [load]);

  function submitFilters(event: FormEvent) {
    event.preventDefault();
    setPageNumber(1);
    setSearch(searchInput.trim());
  }

  function changeKind(next: ReportKind) {
    setKind(next);
    setPageNumber(1);
    setStatusFilter("");
    setOrdering("");
  }

  const exportUrl = useMemo(() => {
    const query = new URLSearchParams(queryString);
    query.delete("page");
    query.delete("page_size");
    query.set("format", "csv");
    return `${endpoints[kind]}?${query.toString()}`;
  }, [kind, queryString]);

  const columns = useMemo(() => {
    if (kind === "occupancy" && occupancyLevel === "rooms") return [
      ["block_code", "Block"], ["block_name", "Name"], ["room_number", "Room"], ["beds", "Beds"], ["occupied", "Occupied"], ["available", "Available"], ["occupancy_percent", "Occupancy %"],
    ];
    if (kind === "occupancy") return [
      ["block_code", "Block"], ["block_name", "Name"], ["rooms", "Rooms"], ["beds", "Beds"], ["occupied", "Occupied"], ["available", "Available"], ["occupancy_percent", "Occupancy %"],
    ];
    if (kind === "placements") return [
      ["student_id", "Student ID"], ["student_name", "Student"], ["department", "Department"], ["batch", "Batch"], ["academic_year", "Academic year"], ["block_code", "Block"], ["room_number", "Room"], ["bed_label", "Bed"], ["status_label", "Status"], ["assigned_at", "Assigned"],
    ];
    return [
      ["student_id", "Student ID"], ["student_name", "Student"], ["academic_year", "Academic year"], ["block_code", "Block"], ["room_number", "Room"], ["bed_label", "Bed"], ["status_label", "Status"], ["hold_reason", "Hold reason"], ["submitted_at", "Submitted"],
    ];
  }, [kind, occupancyLevel]);

  function cellValue(row: ReportRow, key: string): string {
    const value = row[key];
    if (key.endsWith("_at")) return formatDate(value);
    if (value === null || value === undefined || value === "") return "—";
    if (key === "occupancy_percent") return `${value}%`;
    return String(value);
  }

  const totalPages = Math.max(1, Math.ceil(result.count / 20));

  return <section className="reports-workspace workspace-panel">
    <div className="dashboard-section-heading report-heading">
      <div><p className="eyebrow">OPERATIONAL REPORTING</p><h2>Reports and exports</h2><p>{kind === "occupancy" ? (role === "PROCTOR" ? "Current physical occupancy in your assigned blocks, derived from active bed assignments." : "Current physical occupancy, derived from active bed assignments in the database.") : (role === "PROCTOR" ? "Reports are limited to your assigned blocks." : "Live reports calculated from database records and your authorized scope.")}</p></div>
      <div className="report-heading-actions"><button className="secondary-button" type="button" onClick={() => window.print()}><Printer size={14}/> Print report</button><a className="primary-button report-export" href={exportUrl}><Download size={14}/> Export CSV</a></div>
    </div>
    <div className="report-tabs" role="tablist" aria-label="Report type">
      <button type="button" role="tab" aria-selected={kind === "occupancy"} className={kind === "occupancy" ? "active" : ""} onClick={() => changeKind("occupancy")}>Occupancy</button>
      <button type="button" role="tab" aria-selected={kind === "placements"} className={kind === "placements" ? "active" : ""} onClick={() => changeKind("placements")}>Placements</button>
      <button type="button" role="tab" aria-selected={kind === "clearance"} className={kind === "clearance" ? "active" : ""} onClick={() => changeKind("clearance")}>Clearance</button>
    </div>
    <form className="report-filter-form" onSubmit={submitFilters}>
      <label className="report-search-field"><span>Search</span><div className="report-search-wrap"><Search size={14}/><input value={searchInput} onChange={(event) => setSearchInput(event.target.value)} placeholder="Student ID, name, block, room…" /></div></label>
      {kind === "occupancy" && <label><span>Group by</span><select value={occupancyLevel} onChange={(event) => { setOccupancyLevel(event.target.value as "blocks" | "rooms"); setPageNumber(1); }}><option value="blocks">Blocks</option><option value="rooms">Rooms</option></select></label>}
      <label><span>Sort by</span><select value={ordering} onChange={(event) => { setOrdering(event.target.value); setPageNumber(1); }}>
        <option value="">Default order</option>
        {kind === "occupancy" ? <>{occupancyLevel === "rooms" ? <><option value="room">Room ascending</option><option value="-room">Room descending</option></> : <><option value="name">Block name A–Z</option><option value="-name">Block name Z–A</option></>}<option value="beds">Bed count low–high</option><option value="-beds">Bed count high–low</option><option value="occupied">Occupied low–high</option><option value="-occupied">Occupied high–low</option></> : kind === "placements" ? <><option value="student">Student ID A–Z</option><option value="-student">Student ID Z–A</option><option value="assigned">Assigned oldest</option><option value="-assigned">Assigned newest</option><option value="status">Status A–Z</option><option value="-status">Status Z–A</option></> : <><option value="submitted">Submitted oldest</option><option value="-submitted">Submitted newest</option><option value="student">Student ID A–Z</option><option value="-student">Student ID Z–A</option><option value="status">Status A–Z</option><option value="-status">Status Z–A</option></>}
      </select></label>
      {kind !== "occupancy" && <label><span>Status</span><select value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPageNumber(1); }}>
        <option value="">All statuses</option>
        {kind === "placements" ? <><option value="ACTIVE">Active</option><option value="RELEASED">Released</option><option value="CANCELLED">Cancelled</option></> : <><option value="SUBMITTED">Submitted</option><option value="ON_HOLD">On hold</option><option value="APPROVED">Approved</option></>}
      </select></label>}
      {kind !== "occupancy" && <label><span>Academic year</span><select value={academicYear} onChange={(event) => { setAcademicYear(event.target.value); setPageNumber(1); }}><option value="">Active academic year</option>{years.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      <label><span>Block</span><select value={block} onChange={(event) => { setBlock(event.target.value); setPageNumber(1); }}><option value="">All visible blocks</option>{blocks.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.name}</option>)}</select></label>
      {kind === "clearance" && <>
        <label><span>From date</span><input type="date" value={fromDate} onChange={(event) => { setFromDate(event.target.value); setPageNumber(1); }}/></label>
        <label><span>To date</span><input type="date" value={toDate} onChange={(event) => { setToDate(event.target.value); setPageNumber(1); }}/></label>
      </>}
      <button className="primary-button report-apply" type="submit"><Filter size={14}/> Apply filters</button>
    </form>
    <div className="report-table-heading"><strong>{result.count.toLocaleString()} matching records</strong><button className="text-button" type="button" onClick={() => void load()} disabled={loading}><RefreshCw size={13}/> Refresh</button></div>
    {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
    <div className="report-table-wrap">
      <table className="report-table"><thead><tr>{columns.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead><tbody>
        {loading && result.results.length === 0 && <tr><td colSpan={columns.length}>Loading report…</td></tr>}
        {!loading && result.results.length === 0 && <tr><td colSpan={columns.length}>No records match the selected filters.</td></tr>}
        {result.results.map((row, index) => <tr key={String(row.id ?? index)}>{columns.map(([key]) => <td key={key}>{cellValue(row, key)}</td>)}</tr>)}
      </tbody></table>
    </div>
    <div className="report-pagination"><span>Page {pageNumber} of {totalPages}</span><div><button className="secondary-button" type="button" disabled={!result.previous || loading} onClick={() => setPageNumber((page) => Math.max(1, page - 1))}>Previous</button><button className="secondary-button" type="button" disabled={!result.next || loading} onClick={() => setPageNumber((page) => page + 1)}>Next</button></div></div>
  </section>;
}
