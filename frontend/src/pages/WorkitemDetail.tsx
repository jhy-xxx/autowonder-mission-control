import { useEffect, useMemo, useState } from 'react';
import type { CSSProperties } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getWorkitem } from '../api';
import type { Dispatch, WorkitemDetail as WorkitemDetailData } from '../types';

const dateFormatter = new Intl.DateTimeFormat('zh-CN', {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
});

const DISPATCH_STATUS_LABELS: Record<string, string> = {
  queued: '排队中',
  running: '执行中',
  succeeded: '已成功',
  failed: '已失败',
  cancelled: '已取消',
};

const DISPATCH_STATUS_COLORS: Record<string, string> = {
  queued: '#8b96b5',
  running: '#7cc4ff',
  succeeded: '#66d9a4',
  failed: '#ff7a7a',
  cancelled: '#c9a0ff',
};

function formatDateTime(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateFormatter.format(date);
}

function timeValue(value: string): number {
  const time = new Date(value).getTime();
  return Number.isNaN(time) ? 0 : time;
}

function badgeStyle(status: string): CSSProperties {
  return {
    ...styles.badge,
    color: DISPATCH_STATUS_COLORS[status] ?? '#c3cbe6',
    borderColor: DISPATCH_STATUS_COLORS[status] ?? '#3a4a78',
  };
}

interface TimelineEntry {
  key: string;
  at: string;
  title: string;
  detail: string;
}

function buildTimeline(dispatches: Dispatch[]): TimelineEntry[] {
  const entries: TimelineEntry[] = [];
  for (const dispatch of dispatches) {
    const step = dispatch.stepName ?? dispatch.stepId;
    entries.push({
      key: `${dispatch.id}-created`,
      at: dispatch.createdAt,
      title: `派发 ${dispatch.id} 创建`,
      detail: `${step} · ${DISPATCH_STATUS_LABELS[dispatch.status] ?? dispatch.status}`,
    });
    if (dispatch.finishedAt) {
      entries.push({
        key: `${dispatch.id}-finished`,
        at: dispatch.finishedAt,
        title: `派发 ${dispatch.id} 结束`,
        detail: `${step} · ${DISPATCH_STATUS_LABELS[dispatch.status] ?? dispatch.status}`,
      });
    }
  }
  return entries.sort((left, right) => timeValue(right.at) - timeValue(left.at));
}

export function WorkitemDetail() {
  const { id } = useParams<{ id: string }>();
  const [detail, setDetail] = useState<WorkitemDetailData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) {
      setDetail(null);
      setLoading(false);
      setError('缺少工单 ID');
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    setDetail(null);

    getWorkitem(id)
      .then((data) => {
        if (!cancelled) setDetail(data);
      })
      .catch((cause: unknown) => {
        if (!cancelled) {
          setError(cause instanceof Error ? cause.message : '加载工单详情失败');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [id]);

  const dispatches = detail?.dispatches ?? [];
  const timeline = useMemo(() => buildTimeline(dispatches), [dispatches]);

  return (
    <main className="page">
      <header>
        <h1>{detail?.title ?? '工单详情'}</h1>
        <p className="muted">工单 {id ?? '未知'}</p>
        <nav className="nav">
          <Link to="/">总览</Link>
          <Link to="/events">事件流</Link>
        </nav>
      </header>

      {loading ? (
        <p className="muted" style={styles.notice}>
          加载中…
        </p>
      ) : null}

      {error ? (
        <p role="alert" style={styles.error}>
          {error}
        </p>
      ) : null}

      {!loading && !error && detail ? (
        <>
          <section style={styles.section}>
            <h2>工单信息</h2>
            <dl style={styles.infoGrid}>
              <div style={styles.infoItem}>
                <dt style={styles.infoLabel}>状态</dt>
                <dd style={styles.infoValue}>{detail.status}</dd>
              </div>
              <div style={styles.infoItem}>
                <dt style={styles.infoLabel}>负责人</dt>
                <dd style={styles.infoValue}>{detail.assigneeId ?? '未指派'}</dd>
              </div>
              <div style={styles.infoItem}>
                <dt style={styles.infoLabel}>更新时间</dt>
                <dd style={styles.infoValue}>{formatDateTime(detail.updatedAt)}</dd>
              </div>
              <div style={styles.infoItem}>
                <dt style={styles.infoLabel}>派发数</dt>
                <dd style={styles.infoValue}>{dispatches.length}</dd>
              </div>
            </dl>
            <div style={styles.description}>
              <span style={styles.infoLabel}>描述</span>
              <p style={styles.descriptionText}>{detail.description ?? '暂无描述'}</p>
            </div>
          </section>

          <section style={styles.section}>
            <h2>时间线</h2>
            {timeline.length === 0 ? (
              <p className="muted">暂无时间线记录</p>
            ) : (
              <ol style={styles.timeline}>
                {timeline.map((entry) => (
                  <li key={entry.key} style={styles.timelineItem}>
                    <span style={styles.timelineDot} />
                    <time style={styles.time}>{formatDateTime(entry.at)}</time>
                    <div>
                      <strong>{entry.title}</strong>
                      <p className="muted" style={styles.inlineMuted}>
                        {entry.detail}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>

          <section style={styles.section}>
            <h2>关联派发</h2>
            {dispatches.length === 0 ? (
              <p className="muted">暂无派发记录</p>
            ) : (
              <div style={styles.tableWrap}>
                <table style={styles.table}>
                  <thead>
                    <tr>
                      <th style={styles.th}>ID</th>
                      <th style={styles.th}>步骤</th>
                      <th style={styles.th}>状态</th>
                      <th style={styles.th}>创建时间</th>
                      <th style={styles.th}>结束时间</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dispatches.map((dispatch) => (
                      <tr key={dispatch.id}>
                        <td style={styles.td}>{dispatch.id}</td>
                        <td style={styles.td}>{dispatch.stepName ?? dispatch.stepId}</td>
                        <td style={styles.td}>
                          <span style={badgeStyle(dispatch.status)}>
                            {DISPATCH_STATUS_LABELS[dispatch.status] ?? dispatch.status}
                          </span>
                        </td>
                        <td style={styles.td}>{formatDateTime(dispatch.createdAt)}</td>
                        <td style={styles.td}>{formatDateTime(dispatch.finishedAt)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section style={styles.section}>
            <h2>产物</h2>
            {dispatches.length === 0 ? (
              <p className="muted">暂无可展示的产物</p>
            ) : (
              <ul style={styles.list}>
                {dispatches.map((dispatch) => (
                  <li key={dispatch.id} style={styles.listItem}>
                    <span>{dispatch.stepName ?? dispatch.stepId}</span>
                    <a
                      href="#"
                      style={styles.link}
                      title="链接占位：产物下载将在后续工单接入"
                      onClick={(event) => event.preventDefault()}
                    >
                      artifact/{dispatch.id}
                    </a>
                  </li>
                ))}
              </ul>
            )}
            <p className="muted" style={styles.inlineMuted}>
              产物链接当前为占位，后续工单接入真实地址。
            </p>
          </section>
        </>
      ) : null}
    </main>
  );
}

export default WorkitemDetail;

const styles = {
  notice: {
    marginTop: 24,
  } as CSSProperties,
  error: {
    marginTop: 24,
    padding: '12px 16px',
    borderRadius: 8,
    border: '1px solid #7a2b2b',
    background: '#2a1216',
    color: '#ffb4b4',
  } as CSSProperties,
  section: {
    marginTop: 28,
  } as CSSProperties,
  infoGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
    gap: 12,
    margin: 0,
  } as CSSProperties,
  infoItem: {
    margin: 0,
    padding: '12px 14px',
    border: '1px solid #22305a',
    borderRadius: 10,
    background: '#111a33',
  } as CSSProperties,
  infoLabel: {
    display: 'block',
    color: '#8b96b5',
    fontSize: 12,
    marginBottom: 4,
  } as CSSProperties,
  infoValue: {
    margin: 0,
    fontSize: 15,
    color: '#e6ecff',
  } as CSSProperties,
  description: {
    marginTop: 12,
    padding: '12px 14px',
    border: '1px solid #22305a',
    borderRadius: 10,
    background: '#111a33',
  } as CSSProperties,
  descriptionText: {
    margin: 0,
    whiteSpace: 'pre-wrap',
    color: '#e6ecff',
  } as CSSProperties,
  timeline: {
    listStyle: 'none',
    margin: 0,
    padding: 0,
    display: 'grid',
    gap: 12,
  } as CSSProperties,
  timelineItem: {
    display: 'grid',
    gridTemplateColumns: '12px 170px 1fr',
    alignItems: 'start',
    gap: 10,
    padding: '10px 12px',
    border: '1px solid #22305a',
    borderRadius: 10,
    background: '#111a33',
  } as CSSProperties,
  timelineDot: {
    width: 8,
    height: 8,
    marginTop: 6,
    borderRadius: '50%',
    background: '#7cc4ff',
  } as CSSProperties,
  time: {
    color: '#8b96b5',
    fontSize: 13,
    whiteSpace: 'nowrap',
  } as CSSProperties,
  inlineMuted: {
    margin: '4px 0 0',
    fontSize: 13,
  } as CSSProperties,
  tableWrap: {
    overflowX: 'auto',
    border: '1px solid #22305a',
    borderRadius: 10,
  } as CSSProperties,
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    fontSize: 14,
  } as CSSProperties,
  th: {
    textAlign: 'left',
    padding: '10px 12px',
    color: '#8b96b5',
    fontWeight: 500,
    borderBottom: '1px solid #22305a',
    whiteSpace: 'nowrap',
  } as CSSProperties,
  td: {
    padding: '10px 12px',
    borderBottom: '1px solid #1a2547',
    whiteSpace: 'nowrap',
  } as CSSProperties,
  badge: {
    display: 'inline-block',
    padding: '2px 8px',
    borderRadius: 999,
    border: '1px solid #3a4a78',
    fontSize: 12,
    lineHeight: '18px',
  } as CSSProperties,
  list: {
    listStyle: 'none',
    margin: 0,
    padding: 0,
    display: 'grid',
    gap: 8,
  } as CSSProperties,
  listItem: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 12,
    padding: '10px 14px',
    border: '1px solid #22305a',
    borderRadius: 10,
    background: '#111a33',
  } as CSSProperties,
  link: {
    color: '#7cc4ff',
    textDecoration: 'none',
    fontSize: 13,
  } as CSSProperties,
};
