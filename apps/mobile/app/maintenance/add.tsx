import { useLocalSearchParams } from 'expo-router';

import AddReminder from '@/features/maintenance/AddReminder';

export default function AddReminderScreen() {
  const params = useLocalSearchParams<{ carId: string; scheduleId?: string }>();
  return <AddReminder carId={params.carId} scheduleId={params.scheduleId} />;
}
