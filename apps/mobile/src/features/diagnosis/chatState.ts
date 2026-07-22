// Screen state machine for the diagnosis conversation. This is the ONE place the
// UI derives its phase from — never scattered booleans. Transitions are driven
// only by the initial GET load, sendTurn start, and the stream events surfaced by
// useDiagnosisStream (question / result / closed / error). It owns no turn logic:
// the server decides phase/safety/closed; this just tracks what the screen shows.

import type { DiagnosisStatus } from './types';

export type ChatPhase = 'loading' | 'idle' | 'sending' | 'complete' | 'closed' | 'error';

export type ChatState = {
  phase: ChatPhase;
  // The user's text for the in-flight turn. Kept on error so Retry can re-send;
  // cleared once a turn resolves successfully.
  pendingText: string | null;
};

export const initialChatState: ChatState = { phase: 'loading', pendingText: null };

export type ChatAction =
  | { type: 'loaded'; status: DiagnosisStatus }
  | { type: 'send'; text: string }
  | { type: 'question' }
  | { type: 'result' }
  | { type: 'closed' }
  | { type: 'error' };

function phaseForStatus(status: DiagnosisStatus): ChatPhase {
  switch (status) {
    case 'complete':
      return 'complete';
    case 'closed':
      return 'closed';
    case 'active':
      return 'idle';
  }
}

export function chatStateReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case 'loaded':
      return { phase: phaseForStatus(action.status), pendingText: null };

    case 'send':
      // Preserve the text in case the turn errors and the user wants to retry.
      return { phase: 'sending', pendingText: action.text };

    case 'question':
      return { phase: 'idle', pendingText: null };

    case 'result':
      return { phase: 'complete', pendingText: null };

    case 'closed':
      return { phase: 'closed', pendingText: null };

    case 'error':
      // Re-enable input and keep the user's text so Retry re-sends it.
      return { ...state, phase: 'error' };
  }
}

// ─── Derived UI predicates (single source for input visibility/enabled) ─────────

export function isInputVisible(phase: ChatPhase): boolean {
  // Hidden while loading, and once the conversation is complete or closed.
  return phase === 'idle' || phase === 'sending' || phase === 'error';
}

export function isInputEnabled(phase: ChatPhase): boolean {
  // Enabled only when awaiting user input; disabled while a turn is in flight.
  return phase === 'idle' || phase === 'error';
}
