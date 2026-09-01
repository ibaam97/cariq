import { api } from '@/services/api';
import type { components } from '@/types/api';

export type ReminderFeed = components['schemas']['ReminderFeedResponse'];
export type ReminderFeedItem = components['schemas']['ReminderFeedItem'];
export type ReminderPreset = components['schemas']['MaintenancePresetOut'];
export type MaintenanceSchedule = components['schemas']['MaintenanceScheduleRead'];
export type MaintenanceEvent = components['schemas']['MaintenanceEventRead'];
export type MaintenanceScheduleCreate = components['schemas']['MaintenanceScheduleCreate'];
export type MaintenanceScheduleUpdate = components['schemas']['MaintenanceScheduleUpdate'];
export type MaintenanceCompleteIn = components['schemas']['MaintenanceCompleteIn'];
export type MaintenanceBulkCreateOut = components['schemas']['MaintenanceBulkCreateOut'];

export async function getReminders(): Promise<ReminderFeed> {
  return api.get<ReminderFeed>('/reminders');
}

export async function markReminderRead(reminderId: string): Promise<void> {
  await api.post(`/reminders/${reminderId}/read`, {});
}

export async function markAllRemindersRead(): Promise<number> {
  const response = await api.post<components['schemas']['ReminderReadAllResponse']>('/reminders/read-all', {});
  return response.marked;
}

export async function listMaintenancePresets(): Promise<ReminderPreset[]> {
  return api.get<ReminderPreset[]>('/maintenance/presets');
}

export async function listCarMaintenance(carId: string): Promise<MaintenanceSchedule[]> {
  return api.get<MaintenanceSchedule[]>(`/cars/${carId}/maintenance`);
}

export async function createCarMaintenance(
  carId: string,
  payload: MaintenanceScheduleCreate,
): Promise<MaintenanceSchedule> {
  return api.post<MaintenanceSchedule>(`/cars/${carId}/maintenance`, payload);
}

export async function bulkCreateCarMaintenance(
  carId: string,
  schedules: MaintenanceScheduleCreate[],
): Promise<MaintenanceBulkCreateOut> {
  return api.post<MaintenanceBulkCreateOut>(`/cars/${carId}/maintenance/bulk`, { schedules });
}

export async function updateMaintenanceSchedule(
  scheduleId: string,
  payload: MaintenanceScheduleUpdate,
): Promise<MaintenanceSchedule> {
  return api.patch<MaintenanceSchedule>(`/maintenance/${scheduleId}`, payload);
}
export async function dismissMaintenanceSchedule(scheduleId: string): Promise<MaintenanceSchedule> {
  return updateMaintenanceSchedule(scheduleId, { status: 'dismissed' });
}

export async function completeMaintenanceSchedule(
  scheduleId: string,
  payload: MaintenanceCompleteIn,
): Promise<MaintenanceSchedule> {
  return api.post<MaintenanceSchedule>(`/maintenance/${scheduleId}/complete`, payload);
}

export async function getMaintenanceHistory(scheduleId: string): Promise<MaintenanceEvent[]> {
  return api.get<MaintenanceEvent[]>(`/maintenance/${scheduleId}/history`);
}
