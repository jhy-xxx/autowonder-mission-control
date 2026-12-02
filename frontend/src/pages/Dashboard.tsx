import { useCallback, useEffect, useMemo, useReducer, useState } from 'react';
import { getDispatches, getOverview } from '../api';
import { DispatchBoard } from '../components/DispatchBoard';
import { EventFeed } from '../components/EventFeed';
import { ExecutorBoard } from '../components/ExecutorBoard';
import { KpiBoard } from '../components/KpiBoard';
import { StatusBanner } from '../components/StatusBanner';
import { WorkitemSwimlanes } from '../components/WorkitemSwimlanes';
import {
  applyDispatches,
  applyOverview,
  applyStreamEvent,
  computeStaleness,
  createInitialState,
  groupWorkitemsByStatus,
  summarizeExecutors,
  type DashboardState,
} from '../components/dashboardState';
import { useSse } from '../components/useSse';
import type { Dispatch, Overview, StreamEvent } from '../types';
import '../components/dashboard.css';

const POLL_INTERVAL_MS = 30_000;
const DISPATCH_LIMIT = 100;

type DashboardAction =
  | { type: 'overview'; overview: Overview; now: number }
  | { type: 'dispatches'; items: Dispatch[] }
  | { type: 'event'; event: StreamEvent; now: number };

function dashboardReducer(state: DashboardState, action: DashboardAction): DashboardState {
  switch (action.type) {
    case 'overview':
      return applyOverview(state, action.overview, action.now);
    case 'dispatches':
      return applyDispatches(state, action.items);
    case 'event':
      return applyStreamEvent(state, action.event, action.now);
    default:
      return state;
  }
}

function errorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === 'string') return reason;
  return '未知错误';
}

export default function Dashboard() {
  const [state, dispatch] = useReducer(dashboardReducer, undefined, createInitialState);
  const [now, setNow] = useState(() => Date.now());
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load(): Promise<void> {
      const [overviewResult, dispatchesResult] = await Promise.allSettled([
        getOverview(),
        getDispatches({ limit: DISPATCH_LIMIT }),
      ]);
      if (cancelled) return;

      if (overviewResult.status === 'fulfilled') {
        dispatch({ type: 'overview', overview: overviewResult.value, now: Date.now() });
        setLoadError(null);
      } else {
        setLoadError(errorMessage(overviewResult.reason));
      }
      if (dispatchesResult.status === 'fulfilled') {
        dispatch({ type: 'dispatches', items: dispatchesResult.value.items });
      }
      setLoading(false);
    }

    void load();
    const timer = window.setInterval(() => {
      void load();
    }, POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const handleStreamEvent = useCallback((event: StreamEvent) => {
    dispatch({ type: 'event', event, now: Date.now() });
  }, []);

  useSse(handleStreamEvent);

  const staleness = useMemo(() => computeStaleness(state, now), [state, now]);
  const executorSummary = useMemo(
    () => summarizeExecutors(state.executors),
    [state.executors],
  );
  const lanes = useMemo(
    () => groupWorkitemsByStatus(state.workitems),
    [state.workitems],
  );

  return (
    <main className="mc-dashboard">
      <header className="mc-masthead">
        <div className="mc-masthead__title">
          <span className="mc-masthead__eyebrow">AUTOWONDER · MISSION CONTROL</span>
          <h1>交付实时大屏</h1>
          <p>执行器 · 工单泳道 · 实时事件流</p>
        </div>
        <StatusBanner
          staleness={staleness}
          platform={state.platform}
          loading={loading}
          loadError={loadError}
          lastUpdatedAt={state.lastUpdatedAt}
          lastEventAt={state.lastEventAt}
          now={now}
        />
      </header>

      <KpiBoard
        kpis={state.kpis}
        executors={executorSummary}
        eventCount={state.eventSeq}
      />

      <ExecutorBoard executors={state.executors} summary={executorSummary} now={now} />

      <WorkitemSwimlanes lanes={lanes} total={state.workitems.length} now={now} />

      <div className="mc-lower">
        <EventFeed entries={state.eventLog} now={now} />
        <DispatchBoard dispatches={state.dispatches} now={now} />
      </div>
    </main>
  );
}
