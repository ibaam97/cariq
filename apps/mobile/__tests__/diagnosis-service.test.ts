/* eslint-disable import/first */

jest.mock('../src/services/api', () => ({
  api: {
    post: jest.fn().mockResolvedValue({ id: 'diag-1', resumed: false }),
    get: jest.fn(),
  },
}));

import { createDiagnosis } from '../src/services/diagnosis';
import { api } from '../src/services/api';

describe('createDiagnosis request body', () => {
  it('does not include user_context', async () => {
    await createDiagnosis({ car_id: 'car-123' });

    expect(api.post).toHaveBeenCalledWith('/diagnosis', { car_id: 'car-123' });
    expect(api.post).not.toHaveBeenCalledWith(
      '/diagnosis',
      expect.objectContaining({ user_context: expect.anything() }),
    );
  });
});