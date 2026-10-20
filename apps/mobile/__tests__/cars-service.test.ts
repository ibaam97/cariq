/* eslint-disable import/first */

jest.mock('../src/services/api', () => ({
  api: {
    post: jest.fn().mockResolvedValue({ id: 'car-1' }),
    get: jest.fn(),
    patch: jest.fn(),
    del: jest.fn(),
  },
}));

import { createCar } from '../src/services/cars';
import { api } from '../src/services/api';

describe('createCar annual mileage payload', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('omits annual_mileage_rate when blank form input is converted to no field', async () => {
    await createCar({
      make: 'Ford',
      model: 'Focus',
      year: 2020,
      fuel_type: 'petrol',
      mileage: 45000,
    });

    expect(api.post).toHaveBeenCalledWith('/cars', {
      make: 'Ford',
      model: 'Focus',
      year: 2020,
      fuel_type: 'petrol',
      mileage: 45000,
    });
    expect(api.post).not.toHaveBeenCalledWith(
      '/cars',
      expect.objectContaining({ annual_mileage_rate: 0 }),
    );
  });

  it('sends annual_mileage_rate as an integer when present', async () => {
    await createCar({
      make: 'Ford',
      model: 'Focus',
      year: 2020,
      fuel_type: 'petrol',
      mileage: 45000,
      annual_mileage_rate: 12000,
    });

    expect(api.post).toHaveBeenCalledWith(
      '/cars',
      expect.objectContaining({ annual_mileage_rate: 12000 }),
    );
  });
});