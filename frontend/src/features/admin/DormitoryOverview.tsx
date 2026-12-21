import { useEffect, useState } from "react";
import { Building2, RefreshCw } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface BlockSummary {
  id: string; code: string; name: string; is_active: boolean;
  room_count: number; bed_count: number; occupied_beds: number; available_beds: number;
}
interface PageResult<T> { count: number; next: string | null; previous: string | null; results: T[]; }

export function DormitoryOverview({ heading }: { heading: string }) {
  const [blocks, setBlocks] = useState<BlockSummary[]>([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true); setError("");
    try {
      const result = await apiRequest<PageResult<BlockSummary>>(`${apiEndpoints.dormitoryBlocks}?page_size=100`);
      setBlocks(result.results); setCount(result.count);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not load authorized dormitory information.");
    } finally { setLoading(false); }
  }

  useEffect(() => { void load(); }, []);

  return <section className="panel admin-panel"><div className="panel-heading"><div><p className="eyebrow">AUTHORIZED DORMITORY VIEW</p><h2>{heading}</h2></div><span className="panel-icon"><Building2 size={19} /></span></div><div className="toolbar-row"><p className="panel-description">Occupancy and available-bed figures are calculated from active bed assignments. Proctor access is limited by assigned block records.</p><button className="secondary-button" type="button" onClick={() => void load()} disabled={loading}><RefreshCw size={13} /> Refresh</button></div>
    {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
    {loading ? <div className="empty-panel">Loading authorized dormitory information…</div> : blocks.length === 0 ? <div className="empty-panel">No dormitory blocks are available in your authorized scope.</div> : <><div className="dormitory-summary-grid"><div><small>Accessible blocks</small><strong>{count}</strong></div><div><small>Rooms in displayed blocks</small><strong>{blocks.reduce((sum, item) => sum + item.room_count, 0)}</strong></div><div><small>Physical beds</small><strong>{blocks.reduce((sum, item) => sum + item.bed_count, 0)}</strong></div><div><small>Occupied beds</small><strong>{blocks.reduce((sum, item) => sum + item.occupied_beds, 0)}</strong></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Block</th><th>Rooms</th><th>Physical beds</th><th>Occupied</th><th>Available</th><th>Status</th></tr></thead><tbody>{blocks.map((block) => <tr key={block.id}><td><strong>{block.code}</strong><small>{block.name}</small></td><td>{block.room_count}</td><td>{block.bed_count}</td><td>{block.occupied_beds}</td><td>{block.available_beds}</td><td>{block.is_active ? "ACTIVE" : "INACTIVE"}</td></tr>)}</tbody></table></div><p className="fine-print">The summary includes the first 100 blocks returned by the API. Total accessible block records: {count}. Use the administrator's dormitory management view to change physical configuration.</p></>}
  </section>;
}
