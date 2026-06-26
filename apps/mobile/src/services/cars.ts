// Cars API client. Types live in src/types/cars.ts.
// Re-exports types for backward compatibility with existing screens.

import { api } from '@/services/api';
import type { Car, CarCreate, CarUpdate, Drivetrain, FuelType, Transmission } from '@/types/cars';

export type {
  Car,
  CarCreate,
  CarUpdate,
  Drivetrain,
  FuelType,
  Transmission,
} from '@/types/cars';

export const FUEL_TYPES: FuelType[] = ['petrol', 'diesel', 'hybrid', 'phev', 'ev'];
export const TRANSMISSIONS: Transmission[] = [
  'manual',
  'automatic',
  'dct',
  'cvt',
  'single_speed',
];
export const DRIVETRAINS: Drivetrain[] = ['fwd', 'rwd', 'awd'];

export const FUEL_LABELS: Record<FuelType, string> = {
  petrol: 'Petrol',
  diesel: 'Diesel',
  hybrid: 'Hybrid',
  phev: 'PHEV',
  ev: 'EV',
};

export const TRANSMISSION_LABELS: Record<Transmission, string> = {
  manual: 'Manual',
  automatic: 'Automatic',
  dct: 'DCT',
  cvt: 'CVT',
  single_speed: 'Single-speed',
};

export const DRIVETRAIN_LABELS: Record<Drivetrain, string> = {
  fwd: 'FWD',
  rwd: 'RWD',
  awd: 'AWD',
};

export function listCars(): Promise<Car[]> {
  return api.get<Car[]>('/cars');
}

export function getCar(id: string): Promise<Car> {
  return api.get<Car>(`/cars/${id}`);
}

export function createCar(payload: CarCreate): Promise<Car> {
  return api.post<Car>('/cars', payload);
}

export function updateCar(id: string, payload: CarUpdate): Promise<Car> {
  return api.patch<Car>(`/cars/${id}`, payload);
}

export function deleteCar(id: string): Promise<void> {
  return api.del(`/cars/${id}`);
}
