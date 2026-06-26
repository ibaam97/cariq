// Boot screen: determines the initial route while showing a splash.
// No content is visible here — all navigation happens in useEffect.
import { useRouter } from 'expo-router';
import { useEffect } from 'react';
import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { COLORS } from '@/lib/constants';
import { api } from '@/services/api';
import { getActiveCarId, getToken, saveActiveCarId } from '@/services/auth';
import type { Car } from '@/types/cars';

export default function Index() {
  const router = useRouter();

  useEffect(() => {
    void boot();

    async function boot() {
      const token = await getToken();
      if (!token) {
        router.replace('/(auth)/login');
        return;
      }
      try {
        const cars = await api.get<Car[]>('/cars');
        if (cars.length === 0) {
          router.replace('/(onboarding)/basics');
          return;
        }
        // Ensure active_car_id is set to a valid car
        const activeId = await getActiveCarId();
        const validActive = cars.find((c) => c.id === activeId);
        if (!validActive) {
          await saveActiveCarId(cars[0].id);
        }
        router.replace('/(tabs)/diagnose');
      } catch {
        // api.ts already clears the token and emits auth-cleared on 401.
        // For other errors, fall back to login so the user can retry.
        router.replace('/(auth)/login');
      }
    }
  }, [router]);

  return (
    <View style={styles.container}>
      <ActivityIndicator size="large" color={COLORS.free} />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: COLORS.bgPrimary },
});
