// Tab navigator layout — defines the four primary app tabs.
// Guards the whole tab group: unauthenticated users are sent to login.
import { Redirect, Tabs } from 'expo-router';
import { ActivityIndicator, View } from 'react-native';
import { COLORS } from '@/lib/constants';
import { useSession } from '@/lib/session';

export default function TabLayout() {
  const { user, loading } = useSession();

  if (loading) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
        <ActivityIndicator />
      </View>
    );
  }

  if (!user) return <Redirect href='/(auth)/login' />;

  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor: COLORS.free,
        tabBarInactiveTintColor: COLORS.infra,
        headerShown: true,
      }}
    >
      <Tabs.Screen name="index" options={{ href: null }} />
      <Tabs.Screen name="diagnose" options={{ title: 'Diagnose' }} />
      <Tabs.Screen name="maintenance" options={{ title: 'Maintenance' }} />
      <Tabs.Screen name="mods" options={{ title: 'Mods' }} />
      <Tabs.Screen name="cars" options={{ title: 'My Cars' }} />
      <Tabs.Screen name="more" options={{ title: 'More' }} />
    </Tabs>
  );
}
