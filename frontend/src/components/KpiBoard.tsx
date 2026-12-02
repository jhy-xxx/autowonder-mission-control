import type { Kpis } from '../types';
import type { ExecutorSummary } from './dashboardState';

interface KpiBoardProps {
  kpis: Kpis | null;
  executors: ExecutorSummary;
  eventCount: number;
}

type KpiTone = 'default' | 'caution' | 'warn';

interface KpiCardProps {
  label: string;
  value: string;
  hint: string;
  tone?: KpiTone;
}

function formatInteger(value: number): string {
  return new Intl.NumberFormat('zh-CN').format(value);
}

function KpiCard({ label, value, hint, tone = 'default' }: KpiCardProps) {
  return (
    <article className={`mc-kpi mc-kpi--${tone}`}>
      <span className="mc-kpi__label">{label}</span>
      <strong className="mc-kpi__value">{value}</strong>
      <span className="mc-kpi__hint">{hint}</span>
    </article>
  );
}

function failureTone(kpis: Kpis | null): KpiTone {
  if (!kpis || kpis.failureRate <= 0) return 'default';
  return kpis.failureRate >= 0.2 ? 'warn' : 'caution';
}

export function KpiBoard({ kpis, executors, eventCount }: KpiBoardProps) {
  return (
    <section className="mc-kpis" aria-label="关键指标">
      <KpiCard
        label="活动工单"
        value={kpis ? formatInteger(kpis.activeWorkitems) : '—'}
        hint="active workitems"
      />
      <KpiCard
        label="运行派发"
        value={kpis ? formatInteger(kpis.runningDispatches) : '—'}
        hint="running dispatches"
      />
      <KpiCard
        label="事件 / 分钟"
        value={kpis ? kpis.eventsPerMinute.toFixed(1) : '—'}
        hint="events per minute"
      />
      <KpiCard
        label="失败率"
        value={kpis ? `${(kpis.failureRate * 100).toFixed(1)}%` : '—'}
        hint="failure rate"
        tone={failureTone(kpis)}
      />
      <KpiCard
        label="执行器在线"
        value={`${executors.online}/${executors.total}`}
        hint={`忙碌 ${executors.busy} · 离线 ${executors.offline}`}
        tone={executors.total > 0 && executors.online === 0 ? 'warn' : 'default'}
      />
      <KpiCard
        label="本次事件"
        value={formatInteger(eventCount)}
        hint="SSE received"
      />
    </section>
  );
}
