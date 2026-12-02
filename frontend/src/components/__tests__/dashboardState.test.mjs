import test from 'node:test';
import assert from 'node:assert/strict';

import {
  EVENT_LOG_LIMIT,
  applyDispatches,
  applyOverview,
  applyStreamEvent,
  computeStaleness,
  createInitialState,
  formatRelativeTime,
  groupWorkitemsByStatus,
  sortDispatchesNewestFirst,
  statusLabel,
  summarizeExecutors,
} from '../dashboardState.ts';

function overviewFixture() {
  return {
    generatedAt: '2026-12-02T00:00:00Z',
    platform: { reachable: true, latencyMs: 12.5 },
    executors: [
      {
        id: 'ex-1',
        name: 'Alice',
        status: 'online',
        lastHeartbeatAt: '2026-12-02T00:00:10Z',
      },
      {
        id: 'ex-2',
        name: 'Bob',
        status: 'busy',
        currentWorkitemId: 'WI-1',
      },
      { id: 'ex-3', name: 'Cara', status: 'offline' },
    ],
    agents: [],
    workitems: [
      {
        id: 'WI-1',
        title: '前端大屏',
        status: 'doing',
        updatedAt: '2026-12-02T00:00:00Z',
      },
      {
        id: 'WI-2',
        title: '后端聚合',
        status: 'todo',
        updatedAt: '2026-12-02T00:01:00Z',
      },
      {
        id: 'WI-3',
        title: '接口契约',
        status: 'done',
        updatedAt: '2026-12-01T00:00:00Z',
      },
    ],
    kpis: {
      activeWorkitems: 2,
      runningDispatches: 1,
      eventsPerMinute: 4.5,
      failureRate: 0.1,
    },
  };
}

function dispatchFixture(id, createdAt, status = 'queued') {
  return {
    id,
    workitemId: 'WI-1',
    stepId: '10004',
    stepName: '开发与自测',
    status,
    createdAt,
    finishedAt: null,
  };
}

test('applyOverview 填充快照并记录更新时间', () => {
  const state = applyOverview(createInitialState(), overviewFixture(), 1000);

  assert.equal(state.lastUpdatedAt, 1000);
  assert.equal(state.generatedAt, '2026-12-02T00:00:00Z');
  assert.equal(state.platform.reachable, true);
  assert.equal(state.executors.length, 3);
  assert.equal(state.workitems.length, 3);
  assert.equal(state.kpis.activeWorkitems, 2);
  assert.equal(state.lastEventAt, null);
});

test('workitem.updated 更新已有工单且不新增重复项', () => {
  const state = applyOverview(createInitialState(), overviewFixture(), 1000);
  const next = applyStreamEvent(
    state,
    {
      type: 'workitem.updated',
      data: {
        id: 'WI-2',
        title: '后端聚合',
        status: 'done',
        updatedAt: '2026-12-02T00:02:00Z',
      },
    },
    2000,
  );

  assert.equal(next.workitems.length, 3);
  assert.equal(next.workitems.find((item) => item.id === 'WI-2').status, 'done');
  assert.equal(next.lastEventAt, 2000);
  assert.equal(next.eventLog[0].type, 'workitem.updated');
  assert.match(next.eventLog[0].summary, /WI-2/);
});

test('workitem.updated 插入新工单到泳道数据头部', () => {
  const state = applyOverview(createInitialState(), overviewFixture(), 1000);
  const next = applyStreamEvent(
    state,
    {
      type: 'workitem.updated',
      data: {
        id: 'WI-9',
        title: '新增工单',
        status: 'todo',
        updatedAt: '2026-12-02T00:03:00Z',
      },
    },
    3000,
  );

  assert.equal(next.workitems.length, 4);
  assert.equal(next.workitems[0].id, 'WI-9');
});

test('dispatch.updated 增量更新派发列表', () => {
  const state = applyOverview(createInitialState(), overviewFixture(), 1000);
  const created = applyStreamEvent(
    state,
    {
      type: 'dispatch.updated',
      data: dispatchFixture('D-2', '2026-12-02T00:00:05Z'),
    },
    4000,
  );

  assert.equal(created.dispatches.length, 1);
  assert.equal(created.dispatches[0].status, 'queued');

  const updated = applyStreamEvent(
    created,
    {
      type: 'dispatch.updated',
      data: dispatchFixture('D-2', '2026-12-02T00:00:05Z', 'succeeded'),
    },
    5000,
  );

  assert.equal(updated.dispatches.length, 1);
  assert.equal(updated.dispatches[0].status, 'succeeded');
  assert.equal(updated.eventLog[0].type, 'dispatch.updated');
});

test('snapshot 事件整体替换列表', () => {
  const state = applyOverview(createInitialState(), overviewFixture(), 1000);
  const snapshot = {
    ...overviewFixture(),
    executors: [overviewFixture().executors[0]],
    workitems: [overviewFixture().workitems[0]],
  };
  const next = applyStreamEvent(state, { type: 'snapshot', data: snapshot }, 6000);

  assert.equal(next.executors.length, 1);
  assert.equal(next.workitems.length, 1);
  assert.equal(next.lastUpdatedAt, 6000);
  assert.equal(next.lastEventAt, 6000);
});

test('snapshot 事件缺少核心字段时不覆盖已有数据', () => {
  const state = applyOverview(createInitialState(), overviewFixture(), 1000);
  const next = applyStreamEvent(
    state,
    { type: 'snapshot', data: { generatedAt: '2026-12-02T00:09:00Z' } },
    7000,
  );

  assert.equal(next.workitems.length, 3);
  assert.equal(next.lastUpdatedAt, 1000);
  assert.equal(next.lastEventAt, 7000);
  assert.equal(next.eventLog[0].summary, '收到快照事件');
});

test('heartbeat 只更新连接时间并限制事件日志长度', () => {
  let state = applyOverview(createInitialState(), overviewFixture(), 1000);
  for (let index = 0; index < EVENT_LOG_LIMIT + 5; index += 1) {
    state = applyStreamEvent(state, { type: 'heartbeat', data: {} }, 10_000 + index);
  }

  assert.equal(state.eventLog.length, EVENT_LOG_LIMIT);
  assert.equal(state.eventSeq, EVENT_LOG_LIMIT + 5);
  assert.equal(state.eventLog[0].type, 'heartbeat');
  assert.equal(state.workitems.length, 3);
});

test('非法事件负载被忽略但仍记录事件时间', () => {
  const state = applyOverview(createInitialState(), overviewFixture(), 1000);
  const next = applyStreamEvent(
    state,
    { type: 'workitem.updated', data: { foo: 'bar' } },
    8000,
  );

  assert.equal(next.workitems.length, 3);
  assert.equal(next.lastEventAt, 8000);
  assert.equal(next.eventLog[0].summary, '工单更新');
});

test('computeStaleness 覆盖无数据、平台不可达、数据过旧与事件静默', () => {
  const noData = computeStaleness(createInitialState(), 0);
  assert.equal(noData.stale, true);
  assert.equal(noData.reason, 'no-data');
  assert.equal(noData.eventWaiting, true);

  const fresh = applyOverview(createInitialState(), overviewFixture(), 10_000);
  const healthy = computeStaleness(fresh, 11_000);
  assert.equal(healthy.stale, false);
  assert.equal(healthy.reason, null);
  assert.equal(healthy.eventWaiting, true);

  const unreachable = {
    ...fresh,
    platform: { reachable: false, latencyMs: 0 },
  };
  const platformDown = computeStaleness(unreachable, 11_000);
  assert.equal(platformDown.stale, true);
  assert.equal(platformDown.reason, 'platform-unreachable');

  const old = computeStaleness(fresh, 10_000 + 61_000);
  assert.equal(old.stale, true);
  assert.equal(old.reason, 'data-old');
  assert.equal(old.dataAgeMs, 61_000);

  const silent = {
    ...fresh,
    lastUpdatedAt: 20_000,
    lastEventAt: 20_000,
  };
  const eventSilent = computeStaleness(silent, 20_000 + 20_000);
  assert.equal(eventSilent.stale, true);
  assert.equal(eventSilent.reason, 'event-silent');
  assert.equal(eventSilent.eventSilent, true);
});

test('groupWorkitemsByStatus 按状态顺序分组并按更新时间倒序', () => {
  const lanes = groupWorkitemsByStatus([
    {
      id: 'a',
      title: 'A',
      status: 'doing',
      updatedAt: '2026-12-02T00:00:00Z',
    },
    {
      id: 'b',
      title: 'B',
      status: 'doing',
      updatedAt: '2026-12-02T01:00:00Z',
    },
    {
      id: 'c',
      title: 'C',
      status: 'weird',
      updatedAt: '2026-12-02T00:00:00Z',
    },
    {
      id: 'd',
      title: 'D',
      status: 'todo',
      updatedAt: '2026-12-02T00:00:00Z',
    },
  ]);

  assert.deepEqual(
    lanes.map((lane) => lane.status),
    ['todo', 'doing', 'weird'],
  );
  assert.deepEqual(
    lanes.map((lane) => lane.label),
    ['待办', '进行中', 'weird'],
  );
  assert.deepEqual(
    lanes[1].items.map((item) => item.id),
    ['b', 'a'],
  );
});

test('statusLabel 覆盖已知状态并保留未知状态', () => {
  assert.equal(statusLabel('todo'), '待办');
  assert.equal(statusLabel('in_progress'), '进行中');
  assert.equal(statusLabel('done'), '已完成');
  assert.equal(statusLabel('mystery'), 'mystery');
});

test('summarizeExecutors 汇总在线、忙碌、离线与未知', () => {
  const summary = summarizeExecutors([
    ...overviewFixture().executors,
    { id: 'ex-4', name: 'Dan', status: 'unknown' },
  ]);

  assert.equal(summary.total, 4);
  assert.equal(summary.online, 2);
  assert.equal(summary.busy, 1);
  assert.equal(summary.offline, 1);
  assert.equal(summary.unknown, 1);
  assert.equal(summary.occupied, 1);
});

test('sortDispatchesNewestFirst 返回倒序副本', () => {
  const input = [
    dispatchFixture('old', '2026-12-02T00:00:00Z'),
    dispatchFixture('new', '2026-12-02T01:00:00Z'),
  ];
  const sorted = sortDispatchesNewestFirst(input);

  assert.equal(sorted[0].id, 'new');
  assert.equal(input[0].id, 'old');
  assert.notEqual(sorted, input);
});

test('applyDispatches 替换并排序派发列表', () => {
  const state = applyOverview(createInitialState(), overviewFixture(), 1000);
  const next = applyDispatches(state, [
    dispatchFixture('old', '2026-12-02T00:00:00Z'),
    dispatchFixture('new', '2026-12-02T01:00:00Z', 'running'),
  ]);

  assert.equal(next.dispatches.length, 2);
  assert.equal(next.dispatches[0].id, 'new');
  assert.equal(next.dispatches[0].status, 'running');
});

test('formatRelativeTime 输出中文相对时间', () => {
  assert.equal(formatRelativeTime(null, 1000), '—');
  assert.equal(formatRelativeTime(1000, 3000), '刚刚');
  assert.equal(formatRelativeTime(1000, 13_000), '12 秒前');
  assert.equal(formatRelativeTime(0, 120_000), '2 分钟前');
  assert.equal(
    formatRelativeTime(
      '2026-12-01T00:00:00Z',
      Date.parse('2026-12-01T02:00:00Z'),
    ),
    '2 小时前',
  );
});
