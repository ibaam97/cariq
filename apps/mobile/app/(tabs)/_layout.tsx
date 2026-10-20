// Tab navigator layout — defines the four primary app tabs.
// Guards the whole tab group: unauthenticated users are sent to login.
import { Redirect, Tabs } from 'expo-router';
import { ActivityIndicator, Text, View } from 'react-native';
import type { ColorValue } from 'react-native';
import { COLORS } from '@/lib/constants';
import { useSession } from '@/lib/session';

// Emoji tab icons — avoids pulling in an icon font dependency. The glyph keeps
// its own colour; size follows the tab bar's requested icon size.
function tabIcon(glyph: string) {
  return function TabIcon({ size }: { focused: boolean; color: ColorValue; size: number }) {
    return <Text style={{ fontSize: size - 2 }}>{glyph}</Text>;
  };
}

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
      <Tabs.Screen
        name="diagnose"
        options={{ title: 'Diagnose', headerShown: false, tabBarIcon: tabIcon('🩺') }}
      />
      <Tabs.Screen
        name="maintenance"
        options={{ title: 'Maintenance', tabBarIcon: tabIcon('🔧') }}
      />
      <Tabs.Screen
        name="garages"
        options={{ title: 'Garages', tabBarIcon: tabIcon('📍') }}
      />
      <Tabs.Screen name="mods" options={{ title: 'Mods', tabBarIcon: tabIcon('⚡') }} />
      <Tabs.Screen name="cars" options={{ title: 'My Cars', tabBarIcon: tabIcon('🚗') }} />
      <Tabs.Screen name="more" options={{ title: 'More', tabBarIcon: tabIcon('☰') }} />
    </Tabs>
  );
}
