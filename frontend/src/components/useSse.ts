import { useEffect, useRef } from 'react';
import { subscribeEvents } from '../api';
import type { StreamEvent } from '../types';

export type SseEventHandler = (event: StreamEvent) => void;

// EventSource 自带断线重连；这里只维持单一订阅，并用 ref 避免回调变化导致重订阅。
export function useSse(onEvent: SseEventHandler): void {
  const handlerRef = useRef(onEvent);
  handlerRef.current = onEvent;

  useEffect(() => {
    const unsubscribe = subscribeEvents((event) => {
      handlerRef.current(event);
    });
    return unsubscribe;
  }, []);
}
