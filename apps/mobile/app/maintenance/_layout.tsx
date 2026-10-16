import { Stack } from 'expo-router';

import HeaderBack from '@/components/HeaderBack';

export default function MaintenanceLayout() {
  return (
    <Stack screenOptions={{ headerLeft: () => <HeaderBack /> }}>
      <Stack.Screen name="add" options={{ title: 'Add reminder' }} />
      <Stack.Screen name="suggested" options={{ title: 'Set up reminders' }} />
      <Stack.Screen name="car/[carId]" options={{ title: 'Car schedules' }} />
      <Stack.Screen name="complete/[scheduleId]" options={{ title: 'Mark done', presentation: 'modal' }} />
      <Stack.Screen name="history/[scheduleId]" options={{ title: 'Service history' }} />
    </Stack>
  );
}
