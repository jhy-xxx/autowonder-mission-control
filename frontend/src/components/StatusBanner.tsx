import type { PlatformStatus } from '../types';
import { formatRelativeTime, type StalenessInfo } from './dashboardState';

interface StatusBannerProps {
  staleness: StalenessInfo;
  platform: PlatformStatus | null;
  loading: boolean;
  loadError: string | null;
  lastUpdatedAt: number;
  lastEventAt: number | null;
  now: number;
}

type BannerTone = 'live' | 'waiting' | 'stale';

function resolveTone(staleness: StalenessInfo): BannerTone {
  if (staleness.reason === 'no-data') return 'waiting';
  return staleness.stale ? 'stale' : 'live';
}

function resolveLabel(tone: BannerTone): string {
  if (tone === 'waiting') return '等待数据';
  return tone === 'stale' ? '数据陈旧' : '实时';
}

export function StatusBanner({
  staleness,
  platform,
  loading,
  loadError,
  lastUpdatedAt,
  lastEventAt,
  now,
}: StatusBannerProps) {
  const tone = resolveTone(staleness);
  const platformText =
    platform === null
      ? '平台状态未知'
      : platform.reachable
        ? `平台可达 · ${Math.round(platform.latencyMs)} ms`
        : '平台不可达';
  const eventText =
    lastEventAt === null
      ? '事件流等待连接'
      : `${staleness.eventSilent ? '事件流静默' : '事件流活跃'} · ${formatRelativeTime(lastEventAt, now)}`;
  const snapshotText = lastUpdatedAt > 0 ? formatRelativeTime(lastUpdatedAt, now) : '尚无快照';

  return (
    <section className={`mc-status mc-status--${tone}`} aria-live="polite">
      <div className="mc-status__badge">
        <span className="mc-status__dot" aria-hidden="true" />
        <strong>{resolveLabel(tone)}</strong>
      </div>
      <dl className="mc-status__facts">
        <div>
          <dt>平台</dt>
          <dd>{platformText}</dd>
        </div>
        <div>
          <dt>事件流</dt>
          <dd>{eventText}</dd>
        </div>
        <div>
          <dt>快照</dt>
          <dd>{snapshotText}</dd>
        </div>
      </dl>
      {loading ? <span className="mc-status__hint">首次加载中…</span> : null}
      {loadError ? (
        <span className="mc-status__error" title={loadError}>
          采集异常：{loadError}
        </span>
      ) : null}
    </section>
  );
}
