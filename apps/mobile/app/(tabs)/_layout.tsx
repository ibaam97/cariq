// Tab navigator layout — defines the four primary app tabs.
import { Tabs } from 'expo-router';
import { COLORS } from '@/lib/constants';

export default function TabLayout() {
  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor: COLORS.teal,
        tabBarInactiveTintColor: COLORS.gray,
        headerShown: true,
      }}
    >
      <Tabs.Screen name="diagnose" options={{ title: 'Diagnose' }} />
      <Tabs.Screen name="maintenance" options={{ title: 'Maintenance' }} />
      <Tabs.Screen name="mods" options={{ title: 'Mods' }} />
      <Tabs.Screen name="more" options={{ title: 'More' }} />
    </Tabs>
  );
}
