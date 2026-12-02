import type {
  Agent,
  Dispatch,
  Executor,
  Kpis,
  Overview,
  PlatformStatus,
  StreamEvent,
  WorkitemSummary,
} from '../types';

export const EVENT_LOG_LIMIT = 50;
export const DEFAULT_DATA_TIMEOUT_MS = 60_000;
export const DEFAULT_EVENT_TIMEOUT_MS = 15_000;

export interface StreamLogEntry {
  id: number;
  type: string;
  receivedAt: number;
  summary: string;
}

export interface DashboardState {
  generatedAt: string | null;
  platform: PlatformStatus | null;
  executors: Executor[];
  agents: Agent[];
  workitems: WorkitemSummary[];
  dispatches: Dispatch[];
  kpis: Kpis | null;
  lastUpdatedAt: number;
  lastEventAt: number | null;
  eventSeq: number;
  eventLog: StreamLogEntry[];
}

export function createInitialState(): DashboardState {
  return {
    generatedAt: null,
    platform: null,
    executors: [],
    agents: [],
    workitems: [],
    dispatches: [],
    kpis: null,
    lastUpdatedAt: 0,
    lastEventAt: null,
    eventSeq: 0,
    eventLog: [],
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function readOverview(data: unknown): Overview | null {
  if (!isRecord(data)) return null;
  const hasCore =
    isRecord(data.platform) &&
    Array.isArray(data.workitems) &&
    Array.isArray(data.executors) &&
    isRecord(data.kpis);
  return hasCore ? (data as unknown as Overview) : null;
}

function readWorkitemPayload(data: unknown): WorkitemSummary | null {
  const candidate = isRecord(data) && isRecord(data.workitem) ? data.workitem : data;
  if (!isRecord(candidate)) return null;
  if (
    typeof candidate.id !== 'string' ||
    typeof candidate.title !== 'string' ||
    typeof candidate.status !== 'string' ||
    typeof candidate.updatedAt !== 'string'
  ) {
    return null;
  }
  return {
    id: candidate.id,
    title: candidate.title,
    status: candidate.status,
    updatedAt: candidate.updatedAt,
    assigneeId: typeof candidate.assigneeId === 'string' ? candidate.assigneeId : null,
  };
}

function readDispatchPayload(data: unknown): Dispatch | null {
  const candidate = isRecord(data) && isRecord(data.dispatch) ? data.dispatch : data;
  if (!isRecord(candidate)) return null;
  if (
    typeof candidate.id !== 'string' ||
    typeof candidate.workitemId !== 'string' ||
    typeof candidate.stepId !== 'string' ||
    typeof candidate.status !== 'string' ||
    typeof candidate.createdAt !== 'string'
  ) {
    return null;
  }
  return {
    id: candidate.id,
    workitemId: candidate.workitemId,
    stepId: candidate.stepId,
    stepName: typeof candidate.stepName === 'string' ? candidate.stepName : undefined,
    status: candidate.status as Dispatch['status'],
    createdAt: candidate.createdAt,
    finishedAt: typeof candidate.finishedAt === 'string' ? candidate.finishedAt : null,
  };
}

function safeStringify(value: unknown): string {
  try {
    const text = JSON.stringify(value);
    if (text === undefined) return String(value);
    return text.length > 120 ? `${text.slice(0, 117)}...` : text;
  } catch {
    return String(value);
  }
}

function summarizeEvent(type: string, data: unknown): string {
  switch (type) {
    case 'snapshot': {
      const overview = readOverview(data);
      if (!overview) return '收到快照事件';
      return `快照 · ${overview.executors.length} 执行器 / ${overview.workitems.length} 工单`;
    }
    case 'workitem.updated': {
      const workitem = readWorkitemPayload(data);
      return workitem
        ? `${workitem.id} · ${workitem.title} · ${workitem.status}`
        : '工单更新';
    }
    case 'dispatch.updated': {
      const dispatch = readDispatchPayload(data);
      return dispatch
        ? `${dispatch.id} · ${dispatch.stepName ?? dispatch.stepId} · ${dispatch.status}`
        : '派发更新';
    }
    case 'heartbeat':
      return '连接心跳';
    default:
      return safeStringify(data);
  }
}

function upsertById<T extends { id: string }>(items: T[], item: T): T[] {
  const index = items.findIndex((current) => current.id === item.id);
  if (index === -1) return [item, ...items];
  const next = items.slice();
  next[index] = item;
  return next;
}

export function applyOverview(
  state: DashboardState,
  overview: Overview,
  now: number,
): DashboardState {
  return {
    ...state,
    generatedAt:
      typeof overview.generatedAt === 'string' ? overview.generatedAt : state.generatedAt,
    platform: isRecord(overview.platform) ? overview.platform : state.platform,
    executors: Array.isArray(overview.executors) ? overview.executors : state.executors,
    agents: Array.isArray(overview.agents) ? overview.agents : state.agents,
    workitems: Array.isArray(overview.workitems) ? overview.workitems : state.workitems,
    kpis: isRecord(overview.kpis) ? overview.kpis : state.kpis,
    lastUpdatedAt: now,
  };
}

export function applyDispatches(state: DashboardState, items: Dispatch[]): DashboardState {
  return { ...state, dispatches: sortDispatchesNewestFirst(items) };
}

export function applyStreamEvent(
  state: DashboardState,
  event: StreamEvent,
  now: number,
): DashboardState {
  const entry: StreamLogEntry = {
    id: state.eventSeq + 1,
    type: event.type,
    receivedAt: now,
    summary: summarizeEvent(event.type, event.data),
  };
  const next: DashboardState = {
    ...state,
    lastEventAt: now,
    eventSeq: entry.id,
    eventLog: [entry, ...state.eventLog].slice(0, EVENT_LOG_LIMIT),
  };

  switch (event.type) {
    case 'snapshot': {
      const overview = readOverview(event.data);
      return overview ? applyOverview(next, overview, now) : next;
    }
    case 'workitem.updated': {
      const workitem = readWorkitemPayload(event.data);
      return workitem ? { ...next, workitems: upsertById(next.workitems, workitem) } : next;
    }
    case 'dispatch.updated': {
      const dispatch = readDispatchPayload(event.data);
      return dispatch
        ? { ...next, dispatches: upsertById(next.dispatches, dispatch) }
        : next;
    }
    default:
      return next;
  }
}

export type StaleReason =
  | 'no-data'
  | 'platform-unreachable'
  | 'data-old'
  | 'event-silent';

export interface StalenessOptions {
  dataTimeoutMs?: number;
  eventTimeoutMs?: number;
}

export interface StalenessInfo {
  stale: boolean;
  reason: StaleReason | null;
  dataAgeMs: number | null;
  eventAgeMs: number | null;
  eventSilent: boolean;
  eventWaiting: boolean;
}

export function computeStaleness(
  state: DashboardState,
  now: number,
  options: StalenessOptions = {},
): StalenessInfo {
  const dataTimeoutMs = options.dataTimeoutMs ?? DEFAULT_DATA_TIMEOUT_MS;
  const eventTimeoutMs = options.eventTimeoutMs ?? DEFAULT_EVENT_TIMEOUT_MS;
  const dataAgeMs = state.lastUpdatedAt > 0 ? Math.max(0, now - state.lastUpdatedAt) : null;
  const eventAgeMs =
    state.lastEventAt !== null ? Math.max(0, now - state.lastEventAt) : null;
  const eventWaiting = state.lastEventAt === null;
  const eventSilent = eventAgeMs !== null && eventAgeMs > eventTimeoutMs;
  const base = { dataAgeMs, eventAgeMs, eventSilent, eventWaiting };

  if (state.lastUpdatedAt === 0) {
    return { ...base, stale: true, reason: 'no-data' };
  }
  if (state.platform !== null && !state.platform.reachable) {
    return { ...base, stale: true, reason: 'platform-unreachable' };
  }
  if (dataAgeMs !== null && dataAgeMs > dataTimeoutMs) {
    return { ...base, stale: true, reason: 'data-old' };
  }
  if (eventSilent) {
    return { ...base, stale: true, reason: 'event-silent' };
  }
  return { ...base, stale: false, reason: null };
}

const STATUS_ORDER: Record<string, number> = {
  todo: 0,
  queued: 1,
  doing: 2,
  in_progress: 2,
  running: 3,
  blocked: 4,
  review: 5,
  succeeded: 6,
  done: 7,
  failed: 8,
  cancelled: 9,
};

const STATUS_LABELS: Record<string, string> = {
  todo: '待办',
  queued: '排队',
  doing: '进行中',
  in_progress: '进行中',
  running: '运行中',
  blocked: '阻塞',
  review: '评审中',
  succeeded: '已成功',
  done: '已完成',
  failed: '失败',
  cancelled: '已取消',
  unknown: '未知状态',
};

export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status;
}

function statusRank(status: string): number {
  return STATUS_ORDER[status] ?? 100;
}

function parseTime(value: string): number {
  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? Number.NaN : parsed;
}

function compareUpdatedAtDesc(a: WorkitemSummary, b: WorkitemSummary): number {
  const at = parseTime(a.updatedAt);
  const bt = parseTime(b.updatedAt);
  if (Number.isNaN(at) && Number.isNaN(bt)) return 0;
  if (Number.isNaN(at)) return 1;
  if (Number.isNaN(bt)) return -1;
  return bt - at;
}

export interface WorkitemLane {
  status: string;
  label: string;
  items: WorkitemSummary[];
}

export function groupWorkitemsByStatus(items: WorkitemSummary[]): WorkitemLane[] {
  const groups = new Map<string, WorkitemSummary[]>();
  for (const item of items) {
    const key = item.status.trim() === '' ? 'unknown' : item.status;
    const bucket = groups.get(key);
    if (bucket) bucket.push(item);
    else groups.set(key, [item]);
  }
  return Array.from(groups.entries())
    .sort(([left], [right]) => statusRank(left) - statusRank(right) || left.localeCompare(right))
    .map(([status, laneItems]) => ({
      status,
      label: statusLabel(status),
      items: [...laneItems].sort(compareUpdatedAtDesc),
    }));
}

export interface ExecutorSummary {
  total: number;
  online: number;
  busy: number;
  offline: number;
  unknown: number;
  occupied: number;
}

export function summarizeExecutors(executors: Executor[]): ExecutorSummary {
  const summary: ExecutorSummary = {
    total: executors.length,
    online: 0,
    busy: 0,
    offline: 0,
    unknown: 0,
    occupied: 0,
  };
  for (const executor of executors) {
    switch (executor.status) {
      case 'online':
        summary.online += 1;
        break;
      case 'busy':
        summary.online += 1;
        summary.busy += 1;
        summary.occupied += 1;
        break;
      case 'offline':
        summary.offline += 1;
        break;
      default:
        summary.unknown += 1;
    }
  }
  return summary;
}

export const EXECUTOR_STATUS_LABELS: Record<Executor['status'], string> = {
  online: '在线',
  busy: '忙碌',
  offline: '离线',
  unknown: '未知',
};

export const DISPATCH_STATUS_LABELS: Record<Dispatch['status'], string> = {
  queued: '排队',
  running: '运行中',
  succeeded: '已成功',
  failed: '失败',
  cancelled: '已取消',
};

export function sortDispatchesNewestFirst(dispatches: Dispatch[]): Dispatch[] {
  return [...dispatches].sort((left, right) => {
    const lt = parseTime(left.createdAt);
    const rt = parseTime(right.createdAt);
    if (Number.isNaN(lt) && Number.isNaN(rt)) return 0;
    if (Number.isNaN(lt)) return 1;
    if (Number.isNaN(rt)) return -1;
    return rt - lt;
  });
}

export function formatRelativeTime(
  value: number | string | null | undefined,
  now: number,
): string {
  if (value === null || value === undefined || value === '') return '—';
  const target = typeof value === 'number' ? value : Date.parse(value);
  if (Number.isNaN(target)) return '—';
  const delta = now - target;
  if (delta <= 0) return '刚刚';
  const seconds = Math.floor(delta / 1000);
  if (seconds < 5) return '刚刚';
  if (seconds < 60) return `${seconds} 秒前`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} 分钟前`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} 小时前`;
  const days = Math.floor(hours / 24);
  return `${days} 天前`;
}
