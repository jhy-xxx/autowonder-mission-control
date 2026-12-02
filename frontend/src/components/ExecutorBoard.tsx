import type { Executor } from '../types';
import {
  EXECUTOR_STATUS_LABELS,
  formatRelativeTime,
  type ExecutorSummary,
} from './dashboardState';

interface ExecutorBoardProps {
  executors: Executor[];
  summary: ExecutorSummary;
  now: number;
}

function concurrencyLabel(executor: Executor): string {
  if (executor.status === 'busy') return '占用中';
  if (executor.status === 'online') return '空闲';
  return '不可用';
}

export function ExecutorBoard({ executors, summary, now }: ExecutorBoardProps) {
  return (
    <section className="mc-panel mc-panel--executors" aria-label="执行器">
      <header className="mc-panel__head">
        <div>
          <h2>执行器</h2>
          <p className="mc-panel__sub">在线 / 并发 / 心跳</p>
        </div>
        <p className="mc-panel__meta">
          在线 {summary.online} · 忙碌 {summary.busy} · 离线 {summary.offline} · 未知{' '}
          {summary.unknown}
        </p>
      </header>
      {executors.length === 0 ? (
        <p className="mc-empty">暂无执行器数据，等待快照。</p>
      ) : (
        <div className="mc-exec-grid">
          {executors.map((executor) => (
            <article
              key={executor.id}
              className={`mc-exec mc-exec--${executor.status}`}
            >
              <header className="mc-exec__head">
                <div>
                  <h3>{executor.name}</h3>
                  <span className="mc-exec__id">{executor.id}</span>
                </div>
                <span className="mc-exec__state">
                  <i aria-hidden="true" />
                  {EXECUTOR_STATUS_LABELS[executor.status]}
                </span>
              </header>
              <dl className="mc-exec__facts">
                <div>
                  <dt>心跳</dt>
                  <dd>{formatRelativeTime(executor.lastHeartbeatAt, now)}</dd>
                </div>
                <div>
                  <dt>并发</dt>
                  <dd>{concurrencyLabel(executor)}</dd>
                </div>
                <div className="mc-exec__workitem">
                  <dt>当前工单</dt>
                  <dd>{executor.currentWorkitemId ?? '空闲'}</dd>
                </div>
              </dl>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
