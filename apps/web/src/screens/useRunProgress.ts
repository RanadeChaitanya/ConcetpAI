import { useQuery } from "@tanstack/react-query";
import { useEffect, useReducer, useState } from "react";
import { api, reportParseFailure } from "../api/client";
import type { RunEvent } from "../api/contracts";
import { runEventSchema } from "../api/schemas";
import { INITIAL, applyEvent, applyStatus, isFinished, type Progress } from "./progress";

export const POLL_MS = 3000;
const MAX_SSE_ERRORS = 3;

type Action = { kind: "event"; event: RunEvent } | { kind: "invalid" };
type State = Progress & { invalid: boolean };

function reduce(state: State, action: Action): State {
  if (action.kind === "invalid") return { ...state, invalid: true };
  return { ...applyEvent(state, action.event), invalid: state.invalid };
}

/**
 * Run progress from the SSE stream. The browser reconnects with Last-Event-ID; after
 * repeated failures, or without EventSource, it polls GET /v1/runs/{id} every 3 seconds.
 */
export function useRunProgress(runId: string) {
  const [state, dispatch] = useReducer(reduce, { ...INITIAL, invalid: false });
  const [polling, setPolling] = useState(() => typeof EventSource === "undefined");
  const finished = isFinished(state);

  useEffect(() => {
    if (polling || finished) return;
    const source = new EventSource(api.eventsUrl(runId));
    let errors = 0;
    source.onmessage = (message: MessageEvent<string>) => {
      errors = 0;
      let data: unknown;
      try {
        data = JSON.parse(message.data);
      } catch {
        data = undefined;
      }
      const parsed = runEventSchema.safeParse(data);
      if (parsed.success) return dispatch({ kind: "event", event: parsed.data });
      reportParseFailure("RunEvent", parsed.error);
      dispatch({ kind: "invalid" });
    };
    source.onerror = () => {
      errors += 1;
      if (source.readyState === EventSource.CLOSED || errors >= MAX_SSE_ERRORS) {
        source.close();
        setPolling(true);
      }
    };
    return () => source.close();
  }, [runId, polling, finished]);

  const status = useQuery({
    queryKey: ["run", runId],
    queryFn: () => api.getRun(runId),
    refetchInterval: polling && !finished ? POLL_MS : false,
  });

  // The stream replays every event, so the polled status only leads before the first event
  // and while polling.
  const useStatus = status.data && (polling || state.lastSeq === 0);
  const progress = useStatus ? applyStatus(state, status.data) : state;
  return { progress, polling, invalid: state.invalid || status.isError };
}
