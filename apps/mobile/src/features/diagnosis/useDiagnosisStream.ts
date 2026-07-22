// The diagnosis stream hook. Owns the EventSource lifecycle and translates SSE
// events + GET-state loads into reducer actions. We control reconnect ourselves:
// on drop we close and refetch persisted state (the source of truth) rather than
// letting the socket auto-resume.

import { useCallback, useEffect, useReducer, useRef } from 'react';
import EventSource from 'react-native-sse';

import { api } from '@/services/api';
import { getToken } from '@/services/auth';
import { formatCarLabel } from '@/types/cars';

import { diagnosisReducer, initialDiagnosisState } from './reducer';
import {
  normaliseHistoryMessages,
  normaliseStateResult,
  normaliseStreamResult,
  type DiagnosisStateResponse,
  type StreamResultPayload,
} from './types';

const BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000';

type TurnEvent = 'question' | 'result' | 'closed' | 'done';

function nowIso(): string {
  return new Date().toISOString();
}

export function useDiagnosisStream(diagnosisId: string) {
  const [state, dispatch] = useReducer(diagnosisReducer, initialDiagnosisState);
  const esRef = useRef<EventSource<TurnEvent> | null>(null);

  const closeStream = useCallback(() => {
    const es = esRef.current;
    if (es) {
      es.removeAllEventListeners();
      es.close();
      esRef.current = null;
    }
  }, []);

  const refetchState = useCallback(async () => {
    const data = await api.get<DiagnosisStateResponse>(`/diagnosis/${diagnosisId}`);
    dispatch({
      type: 'hydrate',
      status: data.status,
      messages: normaliseHistoryMessages(data.messages),
      result: normaliseStateResult(data.result),
      carLabel: formatCarLabel(data.car_year, data.car_make, data.car_model),
    });
  }, [diagnosisId]);

  // Initial load so a returning user sees history before sending anything.
  useEffect(() => {
    void refetchState();
  }, [refetchState]);

  // Always close the socket on unmount.
  useEffect(() => closeStream, [closeStream]);

  const sendTurn = useCallback(
    async (userMessage: string) => {
      closeStream();
      dispatch({ type: 'user_message', content: userMessage, created_at: nowIso() });
      dispatch({ type: 'stream_start' });

      const token = await getToken();
      const es = new EventSource<TurnEvent>(`${BASE_URL}/diagnosis/${diagnosisId}/turn`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token ?? ''}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ user_message: userMessage }),
        // Disable the library's auto-reconnect — WE control reconnect via refetch.
        pollingInterval: 0,
      });
      esRef.current = es;

      es.addEventListener('question', (event) => {
        const payload = JSON.parse(event.data ?? '{}') as { message: string; intent: string };
        dispatch({
          type: 'question',
          message: payload.message,
          intent: payload.intent,
          created_at: nowIso(),
        });
      });

      es.addEventListener('result', (event) => {
        const payload = JSON.parse(event.data ?? '{}') as StreamResultPayload;
        dispatch({ type: 'result', result: normaliseStreamResult(payload), created_at: nowIso() });
      });

      es.addEventListener('closed', (event) => {
        const payload = JSON.parse(event.data ?? '{}') as { reason: string };
        dispatch({ type: 'closed', reason: payload.reason });
      });

      es.addEventListener('done', () => {
        closeStream();
        dispatch({ type: 'stream_done' });
      });

      es.addEventListener('error', (event) => {
        closeStream();
        // The daily spend cap is a pre-stream 503; surface a capacity banner and
        // do not reconcile (nothing was persisted for this turn).
        if ('xhrStatus' in event && event.xhrStatus === 503) {
          dispatch({ type: 'capacity_reached' });
          return;
        }
        // A genuine drop mid-turn: reconcile from persisted state, do not resume.
        dispatch({ type: 'stream_error' });
        void refetchState();
      });
    },
    [closeStream, diagnosisId, refetchState],
  );

  return { ...state, sendTurn, refetchState };
}
