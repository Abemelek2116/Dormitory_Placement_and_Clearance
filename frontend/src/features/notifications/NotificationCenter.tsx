import { useEffect, useState } from "react";
import { Bell, CheckCheck, ExternalLink } from "lucide-react";
import { apiRequest } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

type NotificationItem = { id: string; category: string; title: string; message: string; target_path: string; read_at: string | null; created_at: string };
type Page<T> = { count: number; results: T[] };

export function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function refreshCount() {
    try {
      const result = await apiRequest<{ unread_count: number }>(apiEndpoints.notificationUnreadCount);
      setUnread(result.unread_count);
    } catch { /* The dashboard remains usable if notification polling is unavailable. */ }
  }

  async function openPanel() {
    const next = !open;
    setOpen(next);
    if (!next) return;
    setLoading(true);
    setError("");
    try {
      const result = await apiRequest<Page<NotificationItem>>(apiEndpoints.notifications);
      setItems(result.results);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Notifications could not be loaded.");
    } finally { setLoading(false); }
  }

  async function markRead(id: string) {
    setError("");
    try {
      await apiRequest<void>(`${apiEndpoints.notifications}${id}/read/`, { method: "POST" });
      setItems((current) => current.map((item) => item.id === id ? { ...item, read_at: new Date().toISOString() } : item));
      await refreshCount();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The notification could not be updated.");
    }
  }

  async function markAllRead() {
    setError("");
    try {
      await apiRequest<{ updated: number }>(apiEndpoints.notificationReadAll, { method: "POST" });
      setItems((current) => current.map((item) => ({ ...item, read_at: item.read_at ?? new Date().toISOString() })));
      setUnread(0);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Notifications could not be updated.");
    }
  }

  useEffect(() => {
    void refreshCount();
    const timer = window.setInterval(() => { void refreshCount(); }, 60000);
    return () => window.clearInterval(timer);
  }, []);

  return <div className="notification-center">
    <button className="notification-trigger" type="button" aria-label={`Notifications, ${unread} unread`} aria-live="polite" aria-expanded={open} onClick={() => void openPanel()}>
      <Bell size={16} />{unread > 0 && <span>{unread > 99 ? "99+" : unread}</span>}
    </button>
    {open && <section className="notification-popover" aria-label="Notifications">
      <div className="notification-popover-heading"><div><strong>Notifications</strong><small>{unread} unread</small></div><button type="button" className="text-button" onClick={() => void markAllRead()} disabled={!unread}><CheckCheck size={14}/> Read all</button></div>
      {loading && <p className="muted-empty">Loading notifications…</p>}
      {error && <p className="form-alert form-alert-error">{error}</p>}
      {!loading && !error && items.length === 0 && <p className="muted-empty">You have no notifications yet.</p>}
      <div className="notification-list">
        {items.map((item) => <article className={`notification-item ${item.read_at ? "is-read" : "is-unread"}`} key={item.id}>
          <div><small>{item.category.replaceAll("_", " ")} · {new Date(item.created_at).toLocaleString()}</small><strong>{item.title}</strong><p>{item.message}</p></div>
          <div className="notification-actions">
            {!item.read_at && <button className="text-button" type="button" onClick={() => void markRead(item.id)}>Mark read</button>}
            {item.target_path && <a className="text-button" href={item.target_path} aria-label="Open related page"><ExternalLink size={13}/></a>}
          </div>
        </article>)}
      </div>
      <button className="notification-close" type="button" onClick={() => setOpen(false)}>Close</button>
    </section>}
  </div>;
}
