import type {
  DispatchList,
  HealthResponse,
  Overview,
  StreamEvent,
  WorkitemDetail,
} from './types';

const API_BASE = import.meta.env.VITE_API_BASE ?? '';
const STREAM_EVENT_TYPES = ['snapshot', 'workitem.updated', 'dispatch.updated', 'heartbeat'];

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}/api${path}`, {
    headers: { Accept: 'application/json' },
    ...init,
  });
  if (!response.ok) {
    throw new Error(`GET ${path} failed: ${response.status} ${response.statusText}`);
  }
  return (await response.json()) as T;
}

export function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/health');
}

export function getOverview(): Promise<Overview> {
  return request<Overview>('/overview');
}

export function getWorkitem(id: string): Promise<WorkitemDetail> {
  return request<WorkitemDetail>(`/workitems/${encodeURIComponent(id)}`);
}

export interface DispatchQuery {
  status?: string;
  workitemId?: string;
  limit?: number;
}

export function getDispatches(query: DispatchQuery = {}): Promise<DispatchList> {
  const search = new URLSearchParams();
  if (query.status) search.set('status', query.status);
  if (query.workitemId) search.set('workitemId', query.workitemId);
  if (query.limit !== undefined) search.set('limit', String(query.limit));
  const suffix = search.size > 0 ? `?${search.toString()}` : '';
  return request<DispatchList>(`/dispatches${suffix}`);
}

export function subscribeEvents(onEvent: (event: StreamEvent) => void): () => void {
  const source = new EventSource(`${API_BASE}/api/events/stream`);
  const handler = (event: MessageEvent<string>) => {
    onEvent({ type: event.type, data: JSON.parse(event.data) as unknown });
  };
  for (const type of STREAM_EVENT_TYPES) {
    source.addEventListener(type, handler as EventListener);
  }
  return () => source.close();
}
