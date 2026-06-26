// TODO: Replace with generated types from packages/shared-types

export type FuelType = 'petrol' | 'diesel' | 'hybrid' | 'phev' | 'ev';
export type Transmission = 'manual' | 'automatic' | 'dct' | 'cvt' | 'single_speed';
export type Drivetrain = 'fwd' | 'rwd' | 'awd';

export type Car = {
  id: string;
  user_id: string;
  make: string;
  model: string;
  year: number;
  mileage: number | null;
  fuel_type: FuelType;
  transmission: Transmission | null;
  drivetrain: Drivetrain | null;
  last_service_date: string | null;
  tyre_date: string | null;
  nct_mot_due: string | null;
  created_at: string;
  updated_at: string;
};

export type CarCreate = {
  make: string;
  model: string;
  year: number;
  fuel_type: FuelType;
  transmission?: Transmission | null;
  drivetrain?: Drivetrain | null;
  mileage?: number | null;
  last_service_date?: string | null;
  tyre_date?: string | null;
  nct_mot_due?: string | null;
};

export type CarUpdate = {
  make?: string;
  model?: string;
  year?: number;
  fuel_type?: FuelType;
  transmission?: Transmission | null;
  drivetrain?: Drivetrain | null;
  mileage?: number | null;
  last_service_date?: string | null;
  tyre_date?: string | null;
  nct_mot_due?: string | null;
};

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
