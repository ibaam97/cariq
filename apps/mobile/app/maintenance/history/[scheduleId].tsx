import { useLocalSearchParams } from 'expo-router';

import ServiceHistory from '@/features/maintenance/ServiceHistory';

export default function ServiceHistoryScreen() {
  const params = useLocalSearchParams<{ scheduleId: string }>();
  return <ServiceHistory scheduleId={params.scheduleId} />;
}
