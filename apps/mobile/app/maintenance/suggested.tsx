import { useLocalSearchParams } from 'expo-router';

import SuggestedSchedules from '@/features/maintenance/SuggestedSchedules';

export default function SuggestedSchedulesScreen() {
  const params = useLocalSearchParams<{ carId: string }>();
  return <SuggestedSchedules carId={params.carId} />;
}
