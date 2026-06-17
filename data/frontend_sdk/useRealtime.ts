// React Hook:实时数据订阅
import { useEffect, useState } from 'react';
import { audit } from './client';

export function useRealtime<T = any>(channel: string = 'tasks'): T | null {
  const [data, setData] = useState<T | null>(null);
  useEffect(() => {
    const unsub = audit.subscribeSSE(channel, (msg) => {
      setData(msg);
    });
    return unsub;
  }, [channel]);
  return data;
}
