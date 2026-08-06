// Onboarding step 2: optional service dates and mileage.
import { useMemo, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { DatePickerField } from '@/components/DatePickerField';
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

export default function ServiceInfoScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{
    make: string;
    model: string;
    year: string;
    fuel_type: FuelType;
    transmission?: Transmission;
    drivetrain?: Drivetrain;
  }>();

  const [mileage, setMileage] = useState('');
  const [annualMileageRate, setAnnualMileageRate] = useState('');
  const [lastService, setLastService] = useState<string | null>(null);
  const [tyreDate, setTyreDate] = useState<string | null>(null);
  const [nctDate, setNctDate] = useState<string | null>(null);

  const [errors, setErrors] = useState<Record<string, string | null>>({});

  // Service / tyre dates can't be in the future; NCT/MOT due dates can.
  const today = useMemo(() => new Date(), []);
  const minDate = useMemo(() => new Date(1980, 0, 1), []);

  const validate = (): boolean => {
    const newErrors: Record<string, string | null> = {};
    if (mileage && (!/^\d+$/.test(mileage) || Number(mileage) > 1_000_000)) {
      newErrors['mileage'] = 'Enter a valid mileage (0–1,000,000)';
    }
    if (annualMileageRate && (!/^\d+$/.test(annualMileageRate) || Number(annualMileageRate) > 100_000)) {
      newErrors['annual_mileage_rate'] = 'Enter a valid annual mileage';
    }
    setErrors(newErrors);
    return Object.values(newErrors).every((e) => !e);
  };

  const handleNext = () => {
    if (!validate()) return;
    router.push({
      pathname: '/(onboarding)/review',
      params: {
        ...params,
        mileage: mileage || '',
        annual_mileage_rate: annualMileageRate || '',
        last_service_date: lastService ?? '',
        tyre_date: tyreDate ?? '',
        nct_mot_due: nctDate ?? '',
      },
    });
  };

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
        <ProgressBar step={2} />

        <Pressable onPress={() => router.back()} style={styles.backBtn} accessibilityRole="button">
          <Text style={styles.backText}>← Back</Text>
        </Pressable>

        <Text style={styles.heading}>Service history</Text>
        <Text style={styles.sub}>
          All fields below are optional — you can fill them in later from your car profile.
        </Text>

        <View style={styles.form}>
          <View>
            <Text style={styles.fieldLabel}>Current mileage</Text>
            <Text style={styles.fieldHint}>Optional · Keeping this up to date improves your maintenance reminders.</Text>
            <TextInput
              style={[styles.input, errors['mileage'] ? styles.inputError : null]}
              placeholder="e.g. 45000"
              placeholderTextColor={COLORS.textSecondary}
              keyboardType="number-pad"
              value={mileage}
              onChangeText={setMileage}
            />
            {errors['mileage'] && <Text style={styles.fieldError}>{errors['mileage']}</Text>}
          </View>

          <View>
            <Text style={styles.fieldLabel}>Roughly how many miles a year? (optional)</Text>
            <Text style={styles.fieldHint}>Defaults to ~8,000</Text>
            <TextInput
              style={[styles.input, errors['annual_mileage_rate'] ? styles.inputError : null]}
              placeholder="e.g. 8000"
              placeholderTextColor={COLORS.textSecondary}
              keyboardType="number-pad"
              value={annualMileageRate}
              onChangeText={setAnnualMileageRate}
            />
            {errors['annual_mileage_rate'] && <Text style={styles.fieldError}>{errors['annual_mileage_rate']}</Text>}
          </View>

          <DatePickerField
            label="Last service date"
            hint="Optional"
            value={lastService}
            onChange={setLastService}
            minimumDate={minDate}
            maximumDate={today}
          />
          <DatePickerField
            label="Last tyre change date"
            hint="Optional"
            value={tyreDate}
            onChange={setTyreDate}
            minimumDate={minDate}
            maximumDate={today}
          />
          <DatePickerField
            label="NCT / MOT due date"
            hint="Optional"
            value={nctDate}
            onChange={setNctDate}
            minimumDate={minDate}
          />
          {/* TODO: IE copy variant — label should reflect NCT vs MOT by user country. */}
        </View>

        <Pressable style={styles.button} onPress={handleNext} accessibilityRole="button">
          <Text style={styles.buttonText}>Next</Text>
        </Pressable>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: COLORS.bgPrimary },
  container: { padding: SPACING.lg, gap: SPACING.lg, paddingBottom: SPACING.xl },
  backBtn: { alignSelf: 'flex-start', marginBottom: -SPACING.sm },
  backText: { color: COLORS.free, fontSize: 15 },
  heading: { fontSize: 26, fontWeight: '700', color: COLORS.textPrimary },
  sub: { fontSize: 15, color: COLORS.textSecondary, marginTop: -SPACING.sm },
  form: { gap: SPACING.lg },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary },
  fieldHint: { fontSize: 12, color: COLORS.textSecondary, marginBottom: SPACING.xs },
  input: {
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    paddingVertical: SPACING.sm + 4,
    paddingHorizontal: SPACING.md,
    fontSize: 16,
    color: COLORS.textPrimary,
  },
  inputError: { borderColor: COLORS.danger },
  fieldError: { fontSize: 12, color: COLORS.danger, marginTop: 2 },
  button: {
    backgroundColor: COLORS.free,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
    marginTop: SPACING.sm,
  },
  buttonText: { color: '#fff', fontSize: 16, fontWeight: '600' },
});

const progressStyles = StyleSheet.create({
  container: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm, marginBottom: SPACING.sm },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: '#D1D5DB' },
  dotActive: { backgroundColor: COLORS.free },
  label: { fontSize: 13, color: COLORS.textSecondary, marginLeft: SPACING.xs },
});
