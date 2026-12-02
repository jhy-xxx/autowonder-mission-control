import { Link, Navigate, Route, Routes, useParams } from 'react-router-dom';

interface PlaceholderProps {
  title: string;
  detail: string;
}

function Placeholder({ title, detail }: PlaceholderProps) {
  return (
    <main className="page">
      <header>
        <h1>AutoWonder Mission Control</h1>
        <p className="muted">W0 骨架 · 仅路由与类型占位</p>
      </header>
      <section>
        <h2>{title}</h2>
        <p>{detail}</p>
      </section>
      <nav className="nav">
        <Link to="/">总览</Link>
        <Link to="/workitems/demo">工单详情</Link>
        <Link to="/events">事件流</Link>
      </nav>
    </main>
  );
}

function WorkitemPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <Placeholder
      title={`工单详情：${id ?? '未知'}`}
      detail="详情视图将在后续工单接入 /api/workitems/{id}。"
    />
  );
}

export default function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <Placeholder
            title="总览"
            detail="实时大屏将在后续工单接入 /api/overview。"
          />
        }
      />
      <Route path="/workitems/:id" element={<WorkitemPage />} />
      <Route
        path="/events"
        element={
          <Placeholder
            title="事件流"
            detail="SSE 事件流将在后续工单接入 /api/events/stream。"
          />
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
