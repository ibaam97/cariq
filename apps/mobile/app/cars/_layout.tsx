// /cars stack — list and add-car screens. Signed-in only.
import { Redirect, Stack } from 'expo-router';
import { ActivityIndicator, View } from 'react-native';
import { useSession } from '@/lib/session';

export default function CarsLayout() {
  const { user, loading } = useSession();

  if (loading) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
        <ActivityIndicator />
      </View>
    );
  }

  if (!user) return <Redirect href='/(auth)/sign-in' />;

  return (
    <Stack>
      <Stack.Screen name="index" options={{ title: 'My cars' }} />
      <Stack.Screen name="new" options={{ title: 'Add car', presentation: 'modal' }} />
    </Stack>
  );
}
