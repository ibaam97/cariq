// Quota UI tests: the limit-reached surface renders the upgrade state (not a chat
// entry), the banner shows the server's numbers, and the entry helper is correct.

import { render } from '@testing-library/react-native';

import LimitReached from '../src/features/diagnosis/LimitReached';
import QuotaBanner from '../src/features/diagnosis/QuotaBanner';
import { formatResetDate } from '../src/features/diagnosis/format';
import { isLimitReached, type Usage } from '../src/services/diagnosis';

const freeAtLimit: Usage = {
  month: '2026-07',
  used: 3,
  limit: 3,
  remaining: 0,
  resets_on: '2026-08-01',
  is_pro: false,
};

const freeWithRemaining: Usage = {
  month: '2026-07',
  used: 2,
  limit: 3,
  remaining: 1,
  resets_on: '2026-08-01',
  is_pro: false,
};

const pro: Usage = {
  month: '2026-07',
  used: 9,
  limit: null,
  remaining: null,
  resets_on: '2026-08-01',
  is_pro: true,
};

describe('isLimitReached', () => {
  it('is true only for a free user with 0 remaining', () => {
    expect(isLimitReached(freeAtLimit)).toBe(true);
    expect(isLimitReached(freeWithRemaining)).toBe(false);
    expect(isLimitReached(pro)).toBe(false);
  });
});

describe('formatResetDate', () => {
  it('formats an ISO date as "Mon D"', () => {
    expect(formatResetDate('2026-08-01')).toBe('Aug 1');
  });
});

describe('LimitReached', () => {
  it('renders the upgrade state and not a chat entry', () => {
    const { getByText, queryByText } = render(
      <LimitReached usage={freeAtLimit} onUpgrade={() => {}} />,
    );

    expect(getByText(/used all 3 free diagnoses this month/)).toBeTruthy();
    expect(getByText('Upgrade to Pro (£4.99/mo)')).toBeTruthy();
    expect(getByText(/reset on Aug 1/)).toBeTruthy();
    // The limit surface must NOT offer a way into a new conversation.
    expect(queryByText('Start a diagnosis')).toBeNull();
  });
});

describe('QuotaBanner', () => {
  it('shows used/limit and the reset date for a free user', () => {
    const { getByText } = render(<QuotaBanner usage={freeWithRemaining} />);
    expect(getByText(/2 of 3 free diagnoses used this month · resets Aug 1/)).toBeTruthy();
  });

  it('shows an unlimited label for Pro', () => {
    const { getByText } = render(<QuotaBanner usage={pro} />);
    expect(getByText(/Pro · unlimited/)).toBeTruthy();
  });
});
