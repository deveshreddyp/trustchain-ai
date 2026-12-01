import { useEffect, useRef } from "react";
import { useTrustChainStore } from "../store/useTrustChainStore";

export function useAuditStream(channel = "global") {
  const pushWsEvent = useTrustChainStore((s) => s.pushWsEvent);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let active = true;
    let retryTimer: number | undefined;

    const connect = () => {
      if (!active) return;
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${proto}//${window.location.host}/ws/v1/audit-stream/${channel}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(evt.data);
          pushWsEvent(parsed);
        } catch {
          // ignore non-json frames
        }
      };

      ws.onclose = () => {
        if (active) {
          retryTimer = window.setTimeout(connect, 2500);
        }
      };
    };

    connect();
    return () => {
      active = false;
      if (retryTimer) window.clearTimeout(retryTimer);
      wsRef.current?.close();
    };
  }, [channel, pushWsEvent]);
}
