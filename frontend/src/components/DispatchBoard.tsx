import type { Dispatch } from '../types';
import {
  DISPATCH_STATUS_LABELS,
  formatRelativeTime,
  sortDispatchesNewestFirst,
} from './dashboardState';

interface DispatchBoardProps {
  dispatches: Dispatch[];
  now: number;
  limit?: number;
}

const DEFAULT_LIMIT = 12;

export function DispatchBoard({ dispatches, now, limit = DEFAULT_LIMIT }: DispatchBoardProps) {
  const visible = sortDispatchesNewestFirst(dispatches).slice(0, limit);

  return (
    <section className="mc-panel mc-panel--dispatches" aria-label="最近派发">
      <header className="mc-panel__head">
        <div>
          <h2>最近派发</h2>
          <p className="mc-panel__sub">dispatch.updated 增量更新</p>
        </div>
        <p className="mc-panel__meta">共 {dispatches.length} 条</p>
      </header>
      {visible.length === 0 ? (
        <p className="mc-empty">暂无派发记录。</p>
      ) : (
        <ul className="mc-dispatches">
          {visible.map((dispatch) => (
            <li key={dispatch.id} className="mc-dispatch">
              <div className="mc-dispatch__main">
                <span className="mc-dispatch__id">{dispatch.id}</span>
                <span className="mc-dispatch__step">
                  {dispatch.stepName ?? dispatch.stepId}
                </span>
              </div>
              <span
                className={`mc-dispatch__status mc-dispatch__status--${dispatch.status}`}
              >
                {DISPATCH_STATUS_LABELS[dispatch.status]}
              </span>
              <span className="mc-dispatch__workitem">{dispatch.workitemId}</span>
              <time
                className="mc-dispatch__time"
                dateTime={
                  Number.isNaN(new Date(dispatch.createdAt).getTime())
                    ? undefined
                    : new Date(dispatch.createdAt).toISOString()
                }
              >
                {formatRelativeTime(dispatch.createdAt, now)}
              </time>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
