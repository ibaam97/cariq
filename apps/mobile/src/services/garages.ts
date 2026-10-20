import { api } from '@/services/api';
import type { components } from '@/types/api';

export type GarageSearchRequest = components['schemas']['GarageSearchRequest'];
export type GarageSearchResponse = components['schemas']['GarageSearchResponse'];

export function searchGarages(payload: GarageSearchRequest): Promise<GarageSearchResponse> {
  return api.post<GarageSearchResponse>('/garages/search', payload);
}
