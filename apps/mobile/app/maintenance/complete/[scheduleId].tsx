import { useLocalSearchParams } from 'expo-router';

import CompleteSheet from '@/features/maintenance/CompleteSheet';

export default function CompleteSheetScreen() {
  const params = useLocalSearchParams<{ scheduleId: string; carId: string }>();
  return <CompleteSheet scheduleId={params.scheduleId} carId={params.carId} />;
}
