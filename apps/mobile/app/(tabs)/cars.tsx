// My Cars tab — list of the user's cars with active-car switching.
import { useCallback, useState } from 'react';
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { COLORS } from '@/lib/constants';
import { getActiveCarId, saveActiveCarId } from '@/services/auth';
import { listCars, type Car } from '@/services/cars';

export default function CarsScreen() {
  const router = useRouter();
  const [cars, setCars] = useState<Car[] | null>(null);
  const [activeCarId, setActiveCarId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [fetched, activeId] = await Promise.all([listCars(), getActiveCarId()]);
      setCars(fetched);
      setActiveCarId(activeId);
    } catch (err) {
      setError((err as Error).message);
      setCars([]);
    }
  }, []);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const selectCar = useCallback(async (id: string) => {
    await saveActiveCarId(id);
    setActiveCarId(id);
  }, []);

  if (cars === null) {
    return (
      <View style={styles.center}>
        <ActivityIndicator />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      {error && <Text style={styles.error}>{error}</Text>}

      <FlatList
        data={cars}
        keyExtractor={(c) => c.id}
        contentContainerStyle={cars.length === 0 ? styles.emptyWrap : styles.listWrap}
        ListEmptyComponent={
          <Text style={styles.empty}>No cars yet. Add your first one to get started.</Text>
        }
        renderItem={({ item }) => {
          const isActive = item.id === activeCarId;
          return (
            <Pressable
              style={[styles.row, isActive && styles.rowActive]}
              onPress={() => selectCar(item.id)}
              accessibilityRole="button"
              accessibilityLabel={`Select ${item.year} ${item.make} ${item.model}`}
            >
              <View style={styles.rowHeader}>
                <Text style={styles.rowTitle}>{item.year} {item.make} {item.model}</Text>
                {isActive && <Text style={styles.activeBadge}>Active</Text>}
              </View>
              <Text style={styles.rowMeta}>{item.fuel_type}{item.mileage != null ? ` · ${item.mileage.toLocaleString()} mi` : ''}</Text>
            </Pressable>
          );
        }}
      />

      <Pressable style={styles.cta} onPress={() => router.push('/cars/new')}>
        <Text style={styles.ctaText}>Add car</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16, gap: 16, backgroundColor: '#fff' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  listWrap: { gap: 12 },
  emptyWrap: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  empty: { color: COLORS.gray, textAlign: 'center', fontSize: 16 },
  error: { color: '#B91C1C' },
  row: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 8,
    padding: 16,
    gap: 4,
  },
  rowActive: {
    borderColor: COLORS.teal,
    backgroundColor: '#F0FDFA',
  },
  rowHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  rowTitle: { fontSize: 16, fontWeight: '600', color: '#111' },
  rowMeta: { fontSize: 14, color: COLORS.gray, textTransform: 'capitalize' },
  activeBadge: {
    fontSize: 12,
    fontWeight: '600',
    color: COLORS.teal,
    backgroundColor: '#CCFBF1',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 99,
  },
  cta: {
    backgroundColor: COLORS.teal,
    borderRadius: 8,
    paddingVertical: 14,
    alignItems: 'center',
  },
  ctaText: { color: '#fff', fontSize: 16, fontWeight: '600' },
});
