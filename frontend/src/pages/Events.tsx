import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { subscribeEvents } from '../api';
import type { StreamEvent } from '../types';

const EVENT_TYPE_LABELS: Record<string, string> = {
  snapshot: '快照',
  'workitem.updated': '工单更新',
  'dispatch.updated': '派发更新',
  heartbeat: '心跳',
};

const EVENT_TYPES = Object.keys(EVENT_TYPE_LABELS);

const EVENT_TYPE_COLORS: Record<string, string> = {
  snapshot: '#7cc4ff',
  'workitem.updated': '#c9a0ff',
  'dispatch.updated': '#ffc46b',
  heartbeat: '#8b96b5',
};

const MAX_EVENTS = 200;

interface ReceivedEvent extends StreamEvent {
  id: string;
  receivedAt: string;
}

function isAlert(event: StreamEvent): boolean {
  if (event.type !== 'dispatch.updated') return false;
  if (typeof event.data !== 'object' || event.data === null) return false;
  return (event.data as { status?: unknown }).status === 'failed';
}

function describePayload(data: unknown): string {
  if (data === null || data === undefined) return '—';
  if (typeof data !== 'object') return String(data);
  try {
    const text = JSON.stringify(data);
    return text.length > 240 ? `${text.slice(0, 240)}…` : text;
  } catch {
    return '[无法序列化的事件数据]';
  }
}

const clockFormatter = new Intl.DateTimeFormat('zh-CN', {
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
});

export function Events() {
  const [events, setEvents] = useState<ReceivedEvent[]>([]);
  const [filter, setFilter] = useState('all');
  const sequence = useRef(0);

  useEffect(() => {
    return subscribeEvents((event) => {
      sequence.current += 1;
      const item: ReceivedEvent = {
        ...event,
        id: `${Date.now()}-${sequence.current}`,
        receivedAt: new Date().toISOString(),
      };
      setEvents((previous) => [item, ...previous].slice(0, MAX_EVENTS));
    });
  }, []);

  const alertCount = useMemo(() => events.filter(isAlert).length, [events]);

  const visibleEvents = useMemo(() => {
    if (filter === 'all') return events;
    if (filter === 'alert') return events.filter(isAlert);
    return events.filter((event) => event.type === filter);
  }, [events, filter]);

  return (
    <main className="page">
      <header>
        <h1>事件流</h1>
        <p className="muted">订阅 /api/events/stream，实时展示事件与告警，按类型筛选、时间倒序</p>
        <nav className="nav">
          <Link to="/">总览</Link>
          <Link to="/workitems/demo">工单详情</Link>
        </nav>
      </header>

      <section style={styles.toolbar}>
        <label style={styles.filterLabel}>
          类型
          <select value={filter} onChange={(event) => setFilter(event.target.value)} style={styles.select}>
            <option value="all">全部</option>
            <option value="alert">仅告警</option>
            {EVENT_TYPES.map((type) => (
              <option key={type} value={type}>
                {EVENT_TYPE_LABELS[type]}（{type}）
              </option>
            ))}
          </select>
        </label>
        <span className="muted" style={styles.counter}>
          共 {events.length} 条 · 告警 {alertCount} 条 · 当前显示 {visibleEvents.length} 条
        </span>
      </section>

      <section style={styles.section}>
        {visibleEvents.length === 0 ? (
          <p className="muted">暂无事件，等待 SSE 推送…</p>
        ) : (
          <ul style={styles.list}>
            {visibleEvents.map((event) => {
              const alert = isAlert(event);
              return (
                <li key={event.id} style={{ ...styles.eventItem, ...(alert ? styles.alertItem : null) }}>
                  <div style={styles.eventHeader}>
                    <span
                      style={{
                        ...styles.badge,
                        color: EVENT_TYPE_COLORS[event.type] ?? '#c3cbe6',
                        borderColor: EVENT_TYPE_COLORS[event.type] ?? '#3a4a78',
                      }}
                    >
                      {EVENT_TYPE_LABELS[event.type] ?? event.type}
                    </span>
                    <code style={styles.typeCode}>{event.type}</code>
                    {alert ? <span style={styles.alertBadge}>告警</span> : null}
                    <time style={styles.time}>{clockFormatter.format(new Date(event.receivedAt))}</time>
                  </div>
                  <code style={styles.payload}>{describePayload(event.data)}</code>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </main>
  );
}

export default Events;

const styles = {
  toolbar: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 16,
    marginTop: 24,
  } as CSSProperties,
  filterLabel: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    color: '#8b96b5',
    fontSize: 13,
  } as CSSProperties,
  select: {
    padding: '6px 10px',
    borderRadius: 8,
    border: '1px solid #2b3a66',
    background: '#111a33',
    color: '#e6ecff',
    fontSize: 13,
  } as CSSProperties,
  counter: {
    fontSize: 13,
  } as CSSProperties,
  section: {
    marginTop: 20,
  } as CSSProperties,
  list: {
    listStyle: 'none',
    margin: 0,
    padding: 0,
    display: 'grid',
    gap: 10,
  } as CSSProperties,
  eventItem: {
    padding: '12px 14px',
    border: '1px solid #22305a',
    borderRadius: 10,
    background: '#111a33',
  } as CSSProperties,
  alertItem: {
    borderColor: '#7a2b2b',
    background: '#2a1216',
  } as CSSProperties,
  eventHeader: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 10,
  } as CSSProperties,
  badge: {
    display: 'inline-block',
    padding: '2px 8px',
    borderRadius: 999,
    border: '1px solid #3a4a78',
    fontSize: 12,
    lineHeight: '18px',
  } as CSSProperties,
  alertBadge: {
    display: 'inline-block',
    padding: '2px 8px',
    borderRadius: 999,
    border: '1px solid #a33a3a',
    background: '#3d1a1a',
    color: '#ff9d9d',
    fontSize: 12,
    lineHeight: '18px',
  } as CSSProperties,
  typeCode: {
    color: '#8b96b5',
    fontSize: 12,
  } as CSSProperties,
  time: {
    marginLeft: 'auto',
    color: '#8b96b5',
    fontSize: 13,
    fontVariantNumeric: 'tabular-nums',
  } as CSSProperties,
  payload: {
    display: 'block',
    marginTop: 8,
    padding: '8px 10px',
    borderRadius: 8,
    background: 'rgba(0, 0, 0, 0.25)',
    color: '#c3cbe6',
    fontSize: 12,
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-all',
  } as CSSProperties,
};
