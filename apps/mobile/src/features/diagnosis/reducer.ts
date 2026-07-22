// Pure reducer for the diagnosis conversation. All rendering is derived from this
// state. It is deliberately free of I/O so it can be unit-tested in isolation and
// so the hook can dispatch both live SSE events and GET-state hydration through it.

import type { DiagnosisMessage, DiagnosisResult, DiagnosisStatus } from './types';

export type DiagnosisState = {
  status: DiagnosisStatus;
  messages: DiagnosisMessage[];
  result: DiagnosisResult | null;
  carLabel: string | null;
  streaming: boolean;
  capacityReached: boolean;
  streamError: boolean;
};

export const initialDiagnosisState: DiagnosisState = {
  status: 'active',
  messages: [],
  result: null,
  carLabel: null,
  streaming: false,
  capacityReached: false,
  streamError: false,
};

export type DiagnosisAction =
  // GET /diagnosis/{id} is the source of truth; hydrate reconciles to it.
  | {
      type: 'hydrate';
      status: DiagnosisStatus;
      messages: DiagnosisMessage[];
      result: DiagnosisResult | null;
      carLabel: string | null;
    }
  | { type: 'user_message'; content: string; created_at: string }
  | { type: 'stream_start' }
  | { type: 'question'; message: string; intent: string; created_at: string }
  | { type: 'result'; result: DiagnosisResult; created_at: string }
  | { type: 'closed'; reason: string }
  | { type: 'stream_done' }
  | { type: 'stream_error' }
  | { type: 'capacity_reached' };

export function diagnosisReducer(
  state: DiagnosisState,
  action: DiagnosisAction,
): DiagnosisState {
  switch (action.type) {
    case 'hydrate':
      return {
        status: action.status,
        messages: action.messages,
        result: action.result,
        carLabel: action.carLabel,
        streaming: false,
        capacityReached: false,
        streamError: false,
      };

    case 'user_message':
      return {
        ...state,
        streamError: false,
        messages: [
          ...state.messages,
          {
            role: 'user',
            phase: null,
            intent: null,
            origin: null,
            content: action.content,
            created_at: action.created_at,
          },
        ],
      };

    case 'stream_start':
      return { ...state, streaming: true, streamError: false, capacityReached: false };

    case 'question':
      return {
        ...state,
        streaming: false,
        messages: [
          ...state.messages,
          {
            role: 'assistant',
            phase: 'gathering',
            intent: action.intent,
            origin: null,
            content: action.message,
            created_at: action.created_at,
          },
        ],
      };

    case 'result':
      // The completed result renders as a card, not a chat bubble; store it and
      // mark the conversation complete.
      return { ...state, streaming: false, status: 'complete', result: action.result };

    case 'closed':
      return { ...state, streaming: false, status: 'closed' };

    case 'stream_done':
      return { ...state, streaming: false };

    case 'stream_error':
      return { ...state, streaming: false, streamError: true };

    case 'capacity_reached':
      return { ...state, streaming: false, capacityReached: true };
  }
}
