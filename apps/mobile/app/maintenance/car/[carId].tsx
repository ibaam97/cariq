import { useLocalSearchParams } from 'expo-router';

import CarSchedules from '@/features/maintenance/CarSchedules';

export default function CarSchedulesScreen() {
  const params = useLocalSearchParams<{ carId: string; scheduleId?: string }>();
  return <CarSchedules carId={params.carId} highlightedScheduleId={params.scheduleId} />;
}
