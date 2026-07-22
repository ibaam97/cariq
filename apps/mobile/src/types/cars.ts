// Car types. The wire shapes (Car, CarCreate, CarUpdate) and the enums are
// generated from the FastAPI schemas into ./api.ts — run `make types` to refresh.
import type { components } from '@/types/api';

export type FuelType = components['schemas']['FuelType'];
export type Transmission = components['schemas']['Transmission'];
export type Drivetrain = components['schemas']['Drivetrain'];

export type Car = components['schemas']['CarRead'];
export type CarCreate = components['schemas']['CarCreate'];
export type CarUpdate = components['schemas']['CarUpdate'];

/** Display label for a car, e.g. "2015 Toyota Corolla". Null unless all parts are present. */
export function formatCarLabel(
  year: number | null,
  make: string | null,
  model: string | null,
): string | null {
  if (year === null || make === null || model === null) return null;
  return `${year} ${make} ${model}`;
}

// Vehicle catalogue lookup shape. Not part of the generated API surface yet, so
// kept here but referencing the generated enums.
export type VehicleModelDetails = {
  make: string;
  model: string;
  body_type: string | null;
  vehicle_category: string | null;
  fuel_types: FuelType[];
  transmission_options: Transmission[];
  drivetrain_options: Drivetrain[];
  production_start_year: number | null;
  production_end_year: number | null;
  country_of_origin: string | null;
};
