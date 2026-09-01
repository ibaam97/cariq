import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { getActiveCarId } from '@/services/auth';
import { updateCar } from '@/services/cars';

type Props = {
  initialMileage?: number | null;
};

export default function UpdateMileageSheet({ initialMileage }: Props) {
  const router = useRouter();
  const [mileage, setMileage] = useState(initialMileage != null ? String(initialMileage) : '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onSave = useCallback(async () => {
    if (saving) return;
    if (!/^\d+$/.test(mileage)) {
      setError('Enter a valid mileage');
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const activeCarId = await getActiveCarId();
      if (!activeCarId) throw new Error('No active car found.');
      await updateCar(activeCarId, { mileage: Number(mileage) });
      router.back();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not update mileage');
    } finally {
      setSaving(false);
    }
  }, [mileage, router, saving]);

  return (
    <View style={styles.container}>
      <Text style={styles.heading}>Update mileage</Text>
      <Text style={styles.sub}>Keeping this current makes estimated reminder dates more accurate.</Text>

      <Text style={styles.label}>Mileage</Text>
      <TextInput
        value={mileage}
        onChangeText={setMileage}
        keyboardType="number-pad"
        style={styles.input}
        placeholder="e.g. 122340"
        placeholderTextColor={COLORS.textSecondary}
      />
      {error ? <Text style={styles.error}>{error}</Text> : null}

      <Pressable style={[styles.cta, saving && styles.ctaDisabled]} onPress={() => void onSave()} disabled={saving}>
        <Text style={styles.ctaText}>{saving ? 'Saving...' : 'Save mileage'}</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: SPACING.lg, gap: SPACING.md, backgroundColor: COLORS.bgPrimary },
  heading: { fontSize: 22, fontWeight: '700', color: COLORS.textPrimary },
  sub: { color: COLORS.textSecondary, fontSize: 14 },
  label: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary },
  input: {
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    minHeight: 48,
    paddingHorizontal: SPACING.md,
    fontSize: 16,
    color: COLORS.textPrimary,
  },
  error: { color: COLORS.danger },
  cta: {
    backgroundColor: COLORS.free,
    borderRadius: 10,
    paddingVertical: 14,
    alignItems: 'center',
  },
  ctaDisabled: { opacity: 0.6 },
  ctaText: { color: '#fff', fontWeight: '700', fontSize: 16 },
});
