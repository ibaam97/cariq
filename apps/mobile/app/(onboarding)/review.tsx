// Onboarding step 3: review entered data and create the car.
import { useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { saveActiveCarId } from '@/services/auth';
import { ApiError } from '@/services/api';
import {
  createCar,
  DRIVETRAIN_LABELS,
  FUEL_LABELS,
  TRANSMISSION_LABELS,
} from '@/services/cars';
import type { Drivetrain, FuelType, Transmission } from '@/types/cars';

function ProgressBar({ step }: { step: number }) {
  return (
    <View style={progressStyles.container}>
      {[1, 2, 3].map((s) => (
        <View key={s} style={[progressStyles.dot, s === step && progressStyles.dotActive]} />
      ))}
      <Text style={progressStyles.label}>{step} of 3</Text>
    </View>
  );
}

function ReviewRow({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <View style={styles.row}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={styles.rowValue}>{value ?? '—'}</Text>
    </View>
  );
}

export default function ReviewScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{
    make: string;
    model: string;
    year: string;
    fuel_type: FuelType;
    transmission?: Transmission;
    drivetrain?: Drivetrain;
    mileage: string;
    annual_mileage_rate: string;
    last_service_date: string;
    tyre_date: string;
    nct_mot_due: string;
  }>();

  const [submitting, setSubmitting] = useState(false);

  const handleCreate = async () => {
    if (submitting) return;
    setSubmitting(true);
    try {
      const car = await createCar({
        make: params.make,
        model: params.model,
        year: Number(params.year),
        fuel_type: params.fuel_type,
        transmission: params.transmission ?? null,
        drivetrain: params.drivetrain ?? null,
        mileage: params.mileage ? Number(params.mileage) : null,
        last_service_date: params.last_service_date || null,
        tyre_date: params.tyre_date || null,
        nct_mot_due: params.nct_mot_due || null,
        ...(params.annual_mileage_rate
          ? { annual_mileage_rate: Number(params.annual_mileage_rate) }
          : {}),
      });
      await saveActiveCarId(car.id);
      router.replace({ pathname: '/maintenance/suggested', params: { carId: car.id } });
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : 'Could not create car. Please try again.';
      Alert.alert('Error', message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <ProgressBar step={3} />

      <Pressable onPress={() => router.back()} style={styles.backBtn} accessibilityRole="button">
        <Text style={styles.backText}>← Back</Text>
      </Pressable>

      <Text style={styles.heading}>Review your car</Text>
      <Text style={styles.sub}>Everything look right? You can edit this later.</Text>

      <View style={styles.card}>
        <ReviewRow label="Make" value={params.make} />
        <ReviewRow label="Model" value={params.model} />
        <ReviewRow label="Year" value={params.year} />
        <ReviewRow label="Fuel type" value={params.fuel_type ? FUEL_LABELS[params.fuel_type] : null} />
        <ReviewRow
          label="Transmission"
          value={params.transmission ? TRANSMISSION_LABELS[params.transmission] : null}
        />
        <ReviewRow
          label="Drivetrain"
          value={params.drivetrain ? DRIVETRAIN_LABELS[params.drivetrain] : null}
        />
        <ReviewRow label="Mileage" value={params.mileage ? `${Number(params.mileage).toLocaleString()} mi` : null} />
        <ReviewRow
          label="Annual mileage"
          value={params.annual_mileage_rate ? `${Number(params.annual_mileage_rate).toLocaleString()} mi/year` : null}
        />
        <ReviewRow label="Last service" value={params.last_service_date || null} />
        <ReviewRow label="Tyre date" value={params.tyre_date || null} />
        <ReviewRow label="NCT / MOT due" value={params.nct_mot_due || null} />
        {/* TODO: IE copy variant — label should reflect NCT vs MOT by user country. */}
      </View>

      <Pressable
        style={[styles.button, submitting && styles.buttonDisabled]}
        onPress={handleCreate}
        disabled={submitting}
        accessibilityRole="button"
      >
        <Text style={styles.buttonText}>{submitting ? 'Creating…' : 'Create my car'}</Text>
      </Pressable>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: SPACING.lg, gap: SPACING.lg, paddingBottom: SPACING.xl, backgroundColor: COLORS.bgPrimary },
  backBtn: { alignSelf: 'flex-start', marginBottom: -SPACING.sm },
  backText: { color: COLORS.free, fontSize: 15 },
  heading: { fontSize: 26, fontWeight: '700', color: COLORS.textPrimary },
  sub: { fontSize: 15, color: COLORS.textSecondary, marginTop: -SPACING.sm },
  card: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 12,
    overflow: 'hidden',
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: SPACING.sm + 4,
    paddingHorizontal: SPACING.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#E5E7EB',
  },
  rowLabel: { fontSize: 14, color: COLORS.textSecondary },
  rowValue: { fontSize: 14, color: COLORS.textPrimary, fontWeight: '500', textTransform: 'capitalize' },
  button: {
    backgroundColor: COLORS.free,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
  },
  buttonDisabled: { opacity: 0.6 },
  buttonText: { color: '#fff', fontSize: 16, fontWeight: '600' },
});

const progressStyles = StyleSheet.create({
  container: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm, marginBottom: SPACING.sm },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: '#D1D5DB' },
  dotActive: { backgroundColor: COLORS.free },
  label: { fontSize: 13, color: COLORS.textSecondary, marginLeft: SPACING.xs },
});
