import { formatRelativeTime, type StreamLogEntry } from './dashboardState';

interface EventFeedProps {
  entries: StreamLogEntry[];
  now: number;
}

function typeTone(type: string): string {
  switch (type) {
    case 'snapshot':
      return 'snapshot';
    case 'workitem.updated':
      return 'workitem';
    case 'dispatch.updated':
      return 'dispatch';
    case 'heartbeat':
      return 'heartbeat';
    default:
      return 'other';
  }
}

export function EventFeed({ entries, now }: EventFeedProps) {
  return (
    <section className="mc-panel mc-panel--events" aria-label="实时事件流">
      <header className="mc-panel__head">
        <div>
          <h2>实时事件流</h2>
          <p className="mc-panel__sub">SSE · 自动重连</p>
        </div>
        <p className="mc-panel__meta">{entries.length} 条</p>
      </header>
      {entries.length === 0 ? (
        <p className="mc-empty">等待事件…</p>
      ) : (
        <ol className="mc-events">
          {entries.map((entry) => (
            <li key={entry.id} className="mc-event">
              <span className={`mc-event__type mc-event__type--${typeTone(entry.type)}`}>
                {entry.type}
              </span>
              <span className="mc-event__summary" title={entry.summary}>
                {entry.summary}
              </span>
              <time
                className="mc-event__time"
                dateTime={new Date(entry.receivedAt).toISOString()}
              >
                {formatRelativeTime(entry.receivedAt, now)}
              </time>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
