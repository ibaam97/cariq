import { api } from '@/services/api';
import type {
  VehicleLookupResult,
  VehicleLookupUnavailable,
} from '@/types/vehicleLookup';

export function lookupVehicle(
  reg: string
): Promise<VehicleLookupResult | VehicleLookupUnavailable> {
  return api.post<VehicleLookupResult | VehicleLookupUnavailable>(
    '/vehicle-lookup',
    { reg }
  );
}
