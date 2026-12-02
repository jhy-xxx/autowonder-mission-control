export type ExecutorStatus = 'online' | 'busy' | 'offline' | 'unknown';

export type AgentStatus = 'idle' | 'working' | 'blocked' | 'offline';

export type DispatchStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';

export interface HealthResponse {
  status: 'ok' | 'degraded';
  version?: string;
}

export interface PlatformStatus {
  reachable: boolean;
  latencyMs: number;
}

export interface Executor {
  id: string;
  name: string;
  status: ExecutorStatus;
  currentWorkitemId?: string | null;
  lastHeartbeatAt?: string | null;
}

export interface Agent {
  id: string;
  name: string;
  roleCode: string;
  status: AgentStatus;
  activeWorkitemId?: string | null;
}

export interface WorkitemSummary {
  id: string;
  title: string;
  status: string;
  assigneeId?: string | null;
  updatedAt: string;
}

export interface Dispatch {
  id: string;
  workitemId: string;
  stepId: string;
  stepName?: string;
  status: DispatchStatus;
  createdAt: string;
  finishedAt?: string | null;
}

export interface WorkitemDetail extends WorkitemSummary {
  description?: string;
  dispatches: Dispatch[];
}

export interface DispatchList {
  items: Dispatch[];
  total: number;
}

export interface Kpis {
  activeWorkitems: number;
  runningDispatches: number;
  eventsPerMinute: number;
  failureRate: number;
}

export interface Overview {
  generatedAt: string;
  platform: PlatformStatus;
  executors: Executor[];
  agents: Agent[];
  workitems: WorkitemSummary[];
  kpis: Kpis;
}

export interface ApiError {
  error: string;
  detail?: string;
}

export interface StreamEvent {
  type: string;
  data: unknown;
}
