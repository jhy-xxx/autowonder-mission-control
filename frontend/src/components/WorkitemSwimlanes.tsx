import { formatRelativeTime, type WorkitemLane } from './dashboardState';

interface WorkitemSwimlanesProps {
  lanes: WorkitemLane[];
  total: number;
  now: number;
}

export function WorkitemSwimlanes({ lanes, total, now }: WorkitemSwimlanesProps) {
  return (
    <section className="mc-panel mc-panel--lanes" aria-label="工单泳道">
      <header className="mc-panel__head">
        <div>
          <h2>工单泳道</h2>
          <p className="mc-panel__sub">按状态列实时分组</p>
        </div>
        <p className="mc-panel__meta">共 {total} 个工单</p>
      </header>
      {lanes.length === 0 ? (
        <p className="mc-empty">暂无工单数据，等待快照或 workitem.updated 事件。</p>
      ) : (
        <div className="mc-lanes">
          {lanes.map((lane) => (
            <section key={lane.status} className="mc-lane">
              <header className="mc-lane__head">
                <span
                  className={`mc-lane__dot mc-lane__dot--${lane.status}`}
                  aria-hidden="true"
                />
                <h3>{lane.label}</h3>
                <span className="mc-lane__count">{lane.items.length}</span>
              </header>
              <div className="mc-lane__body">
                {lane.items.map((item) => (
                  <article key={item.id} className="mc-workitem">
                    <div className="mc-workitem__top">
                      <span className="mc-workitem__id">{item.id}</span>
                      <span className="mc-workitem__time">
                        {formatRelativeTime(item.updatedAt, now)}
                      </span>
                    </div>
                    <p className="mc-workitem__title">{item.title}</p>
                    <div className="mc-workitem__meta">
                      {item.assigneeId ? `负责人 ${item.assigneeId}` : '未指派'}
                    </div>
                  </article>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </section>
  );
}
