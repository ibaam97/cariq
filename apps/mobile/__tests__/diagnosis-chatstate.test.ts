// Screen state machine tests. Drives the reducer with the same actions the screen
// dispatches from GET load + stream events, and asserts input visibility/enabled.

import {
  chatStateReducer,
  initialChatState,
  isInputEnabled,
  isInputVisible,
  type ChatState,
} from '../src/features/diagnosis/chatState';

describe('chatStateReducer', () => {
  it('starts in loading', () => {
    expect(initialChatState.phase).toBe('loading');
  });

  it('derives phase from the GET-loaded status', () => {
    expect(chatStateReducer(initialChatState, { type: 'loaded', status: 'active' }).phase).toBe(
      'idle',
    );
    expect(chatStateReducer(initialChatState, { type: 'loaded', status: 'complete' }).phase).toBe(
      'complete',
    );
    expect(chatStateReducer(initialChatState, { type: 'loaded', status: 'closed' }).phase).toBe(
      'closed',
    );
  });

  it('send → sending with input disabled and text preserved', () => {
    const state = chatStateReducer(
      { phase: 'idle', pendingText: null },
      { type: 'send', text: 'grinding when braking' },
    );
    expect(state.phase).toBe('sending');
    expect(state.pendingText).toBe('grinding when braking');
    expect(isInputVisible('sending')).toBe(true);
    expect(isInputEnabled('sending')).toBe(false);
  });

  it('question → idle with input re-enabled and text cleared', () => {
    const sending: ChatState = { phase: 'sending', pendingText: 'x' };
    const state = chatStateReducer(sending, { type: 'question' });
    expect(state.phase).toBe('idle');
    expect(state.pendingText).toBeNull();
    expect(isInputEnabled('idle')).toBe(true);
  });

  it('result → complete with input hidden', () => {
    const state = chatStateReducer({ phase: 'sending', pendingText: 'x' }, { type: 'result' });
    expect(state.phase).toBe('complete');
    expect(isInputVisible('complete')).toBe(false);
  });

  it('closed → closed with input hidden', () => {
    const state = chatStateReducer({ phase: 'sending', pendingText: 'x' }, { type: 'closed' });
    expect(state.phase).toBe('closed');
    expect(isInputVisible('closed')).toBe(false);
  });

  it('error → error with input re-enabled and the user text preserved', () => {
    const sending: ChatState = { phase: 'sending', pendingText: 'still there' };
    const state = chatStateReducer(sending, { type: 'error' });
    expect(state.phase).toBe('error');
    expect(state.pendingText).toBe('still there');
    expect(isInputEnabled('error')).toBe(true);
    expect(isInputVisible('error')).toBe(true);
  });
});
