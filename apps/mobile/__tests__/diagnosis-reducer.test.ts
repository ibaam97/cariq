// Pure reducer tests for the diagnosis stream. No socket, no I/O — we feed the
// same actions the hook dispatches and assert the rendered state.

import {
  diagnosisReducer,
  initialDiagnosisState,
  type DiagnosisState,
} from '../src/features/diagnosis/reducer';
import {
  extractGatheringText,
  normaliseHistoryMessages,
  normaliseStateResult,
} from '../src/features/diagnosis/types';
import type { DiagnosisMessage, DiagnosisResult } from '../src/features/diagnosis/types';

function makeResult(overrides: Partial<DiagnosisResult> = {}): DiagnosisResult {
  return {
    origin: 'model',
    likely_cause: 'Worn brake pads',
    confidence_pct: 82,
    explanation_md: 'Signs point to worn front brake pads.',
    safety_critical: false,
    difficulty: 'easy',
    currency: 'GBP',
    recommended_next_step: 'book_garage',
    also_possible: [],
    parts: [],
    diy_cost_pence: { low: 1000, high: 2000 },
    garage_cost_pence: { low: 5000, high: 9000 },
    ...overrides,
  };
}

describe('diagnosisReducer', () => {
  it('renders a question then a result into complete state', () => {
    let state: DiagnosisState = initialDiagnosisState;

    state = diagnosisReducer(state, { type: 'stream_start' });
    state = diagnosisReducer(state, {
      type: 'question',
      message: 'When does the noise happen?',
      intent: 'ask',
      created_at: '2026-07-20T10:00:00Z',
    });

    expect(state.status).toBe('active');
    expect(state.messages).toHaveLength(1);
    expect(state.messages[0]).toMatchObject({
      role: 'assistant',
      phase: 'gathering',
      intent: 'ask',
      content: 'When does the noise happen?',
    });
    expect(state.streaming).toBe(false);

    state = diagnosisReducer(state, {
      type: 'stream_start',
    });
    state = diagnosisReducer(state, {
      type: 'result',
      result: makeResult(),
      created_at: '2026-07-20T10:01:00Z',
    });

    expect(state.status).toBe('complete');
    expect(state.result?.likely_cause).toBe('Worn brake pads');
    expect(state.streaming).toBe(false);
    // The completed result is a card, not a chat bubble.
    expect(state.messages).toHaveLength(1);
  });

  it('yields the terminal state on a closed event', () => {
    const state = diagnosisReducer(initialDiagnosisState, {
      type: 'closed',
      reason: 'off_topic',
    });

    expect(state.status).toBe('closed');
    expect(state.streaming).toBe(false);
    expect(state.result).toBeNull();
  });

  it('appends the user message optimistically', () => {
    const state = diagnosisReducer(initialDiagnosisState, {
      type: 'user_message',
      content: 'grinding when braking',
      created_at: '2026-07-20T09:59:00Z',
    });

    expect(state.messages).toHaveLength(1);
    expect(state.messages[0]).toMatchObject({ role: 'user', content: 'grinding when braking' });
  });

  it('hydrate reconciles to the source of truth and clears transient flags', () => {
    const dirty: DiagnosisState = {
      ...initialDiagnosisState,
      streaming: true,
      streamError: true,
      capacityReached: true,
    };

    const state = diagnosisReducer(dirty, {
      type: 'hydrate',
      status: 'complete',
      messages: [],
      result: makeResult({ safety_critical: false }),
      carLabel: '2015 Toyota Corolla',
    });

    expect(state.status).toBe('complete');
    expect(state.streaming).toBe(false);
    expect(state.streamError).toBe(false);
    expect(state.capacityReached).toBe(false);
    expect(state.result).not.toBeNull();
  });

  it('capacity_reached sets the banner flag without touching status', () => {
    const state = diagnosisReducer(initialDiagnosisState, { type: 'capacity_reached' });

    expect(state.capacityReached).toBe(true);
    expect(state.status).toBe('active');
    expect(state.streaming).toBe(false);
  });
});

describe('normaliseStateResult', () => {
  it('maps flat pence columns to nested ranges and preserves origin', () => {
    const result = normaliseStateResult({
      origin: 'safety_escalated',
      likely_cause: 'Brake pads worn',
      confidence_pct: 90,
      explanation_md: 'Worn.',
      safety_critical: true,
      difficulty: 'professional_only',
      currency: 'GBP',
      recommended_next_step: 'seek_professional_urgent',
      also_possible: [],
      parts: [],
      diy_cost_low_pence: null,
      diy_cost_high_pence: null,
      garage_cost_low_pence: 14000,
      garage_cost_high_pence: 22000,
    });

    expect(result).not.toBeNull();
    expect(result?.origin).toBe('safety_escalated');
    expect(result?.diy_cost_pence).toBeNull();
    expect(result?.garage_cost_pence).toEqual({ low: 14000, high: 22000 });
  });

  it('returns null when there is no result', () => {
    expect(normaliseStateResult(null)).toBeNull();
  });
});

describe('normaliseHistoryMessages', () => {
  function msg(overrides: Partial<DiagnosisMessage>): DiagnosisMessage {
    return {
      role: 'assistant',
      phase: 'gathering',
      intent: 'ask',
      origin: null,
      content: '',
      created_at: '2026-07-20T10:00:00Z',
      ...overrides,
    };
  }

  it('extracts the message text from a persisted gathering JSON blob', () => {
    const raw = JSON.stringify({ phase: 'gathering', intent: 'ask', message: 'When does it happen?' });
    expect(extractGatheringText(raw)).toBe('When does it happen?');
  });

  it('leaves plain text untouched', () => {
    expect(extractGatheringText('already text')).toBe('already text');
  });

  it('normalises assistant gathering bubbles but leaves user messages alone', () => {
    const raw = JSON.stringify({ phase: 'gathering', intent: 'ask', message: 'q1' });
    const result = normaliseHistoryMessages([
      msg({ role: 'user', phase: null, intent: null, content: 'raw user text' }),
      msg({ content: raw }),
    ]);

    expect(result[0].content).toBe('raw user text');
    expect(result[1].content).toBe('q1');
  });
});
