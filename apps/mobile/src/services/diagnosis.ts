// Diagnosis API client. Creating a diagnosis enforces the monthly quota server-side
// (429 on exceed). The conversation itself streams via useDiagnosisStream.
// Wire shapes are generated from the FastAPI schemas — run `make types` to refresh.

import { api } from '@/services/api';
import type { components } from '@/types/api';

export type CreateDiagnosisResponse = components['schemas']['CreateDiagnosisResponse'];

export type Usage = components['schemas']['UsageOut'];

export type DiagnosisListItem = components['schemas']['DiagnosisListItemOut'];

export type HomeActive = components['schemas']['HomeActiveOut'];

export type HomeRecentItem = components['schemas']['HomeRecentItemOut'];

export type DiagnosisHome = components['schemas']['DiagnosisHomeOut'];

export type AbandonDiagnosisResponse = components['schemas']['AbandonDiagnosisResponse'];

export function createDiagnosis(
  payload: { car_id?: string | null } = {},
): Promise<CreateDiagnosisResponse> {
  // user_context is server-assembled; never sent from the client
  // (prompt-injection surface).
  return api.post<CreateDiagnosisResponse>('/diagnosis', {
    car_id: payload.car_id ?? null,
  });
}

export function getUsage(): Promise<Usage> {
  return api.get<Usage>('/usage');
}

export function listDiagnoses(): Promise<DiagnosisListItem[]> {
  return api.get<DiagnosisListItem[]>('/diagnoses');
}

// One round trip that populates the whole diagnosis hub: the resumable active
// (if any), server-owned quota, and terminal history.
export function getDiagnosisHome(): Promise<DiagnosisHome> {
  return api.get<DiagnosisHome>('/diagnoses/home');
}

// Frees the single active slot. Does NOT refund quota (consumed on create).
export function abandonDiagnosis(id: string): Promise<AbandonDiagnosisResponse> {
  return api.post<AbandonDiagnosisResponse>(`/diagnosis/${id}/abandon`, {});
}

// Quota is derived SERVER-SIDE and displayed as-is; this only chooses which UI
// surface to show, it never computes remaining/limit.
export function isLimitReached(usage: Usage): boolean {
  return !usage.is_pro && usage.remaining === 0;
}

