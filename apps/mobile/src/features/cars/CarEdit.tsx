import { useCallback, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { DatePickerField } from '@/components/DatePickerField';
import { clearActiveCarId, getActiveCarId } from '@/services/auth';
import {
  deleteCar,
  DRIVETRAINS,
  DRIVETRAIN_LABELS,
  FUEL_TYPES,
  getCar,
  TRANSMISSIONS,
  TRANSMISSION_LABELS,
  updateCar,
} from '@/services/cars';
import { ApiError } from '@/services/api';
import type { Car, Drivetrain, FuelType, Transmission } from '@/types/cars';

const CURRENT_YEAR = new Date().getFullYear();
const MIN_YEAR = 1980;
const MAX_YEAR = CURRENT_YEAR + 1;

const FUEL_LABELS: Record<FuelType, string> = {
  petrol: 'Petrol',
  diesel: 'Diesel',
  hybrid: 'Hybrid',
  phev: 'PHEV',
  ev: 'EV',
};

function Field({
  label,
  value,
  onChange,
  error,
  keyboardType = 'default',
  hint,
  maxLength,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  error?: string | null;
  keyboardType?: React.ComponentProps<typeof TextInput>['keyboardType'];
  hint?: string;
  maxLength?: number;
}) {
  return (
    <View style={styles.field}>
      <Text style={styles.fieldLabel}>{label}</Text>
      {hint ? <Text style={styles.fieldHint}>{hint}</Text> : null}
      <TextInput
        style={[styles.input, error ? styles.inputError : null]}
        value={value}
        onChangeText={onChange}
        keyboardType={keyboardType}
        maxLength={maxLength}
        placeholderTextColor={COLORS.textSecondary}
      />
      {error ? <Text style={styles.fieldError}>{error}</Text> : null}
    </View>
  );
}

export default function CarEdit() {
  const router = useRouter();
  const [car, setCar] = useState<Car | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [make, setMake] = useState('');
  const [model, setModel] = useState('');
  const [year, setYear] = useState('');
  const [fuelType, setFuelType] = useState<FuelType>('petrol');
  const [transmission, setTransmission] = useState<Transmission | null>(null);
  const [drivetrain, setDrivetrain] = useState<Drivetrain | null>(null);
  const [mileage, setMileage] = useState('');
  const [annualMileageRate, setAnnualMileageRate] = useState('');
  const [lastService, setLastService] = useState<string | null>(null);
  const [tyreDate, setTyreDate] = useState<string | null>(null);
  const [nctDate, setNctDate] = useState<string | null>(null);

  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      setLoading(true);
      setLoadError(null);

      getActiveCarId()
        .then((id) => {
          if (!id) throw new Error('No active car found.');
          return getCar(id);
        })
        .then((next) => {
          if (cancelled) return;
          setCar(next);
          setMake(next.make);
          setModel(next.model);
          setYear(String(next.year));
          setFuelType(next.fuel_type);
          setTransmission(next.transmission ?? null);
          setDrivetrain(next.drivetrain ?? null);
          setMileage(next.mileage != null ? String(next.mileage) : '');
          setAnnualMileageRate(next.annual_mileage_rate != null ? String(next.annual_mileage_rate) : '');
          setLastService(next.last_service_date ?? null);
          setTyreDate(next.tyre_date ?? null);
          setNctDate(next.nct_mot_due ?? null);
        })
        .catch((e: unknown) => {
          if (!cancelled) setLoadError(e instanceof Error ? e.message : 'Failed to load car');
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });

      return () => {
        cancelled = true;
      };
    }, []),
  );

  const errors = useMemo(() => {
    const next: Record<string, string> = {};
    if (!make.trim()) next['make'] = 'Required';
    if (!model.trim()) next['model'] = 'Required';

    const y = Number(year.trim());
    if (!year.trim() || !Number.isInteger(y) || y < MIN_YEAR || y > MAX_YEAR) {
      next['year'] = `Must be ${MIN_YEAR}-${MAX_YEAR}`;
    }

    if (mileage && (!/^\d+$/.test(mileage) || Number(mileage) > 1_000_000)) {
      next['mileage'] = 'Enter a valid mileage';
    }

    if (annualMileageRate && (!/^\d+$/.test(annualMileageRate) || Number(annualMileageRate) > 100_000)) {
      next['annual_mileage_rate'] = 'Enter a valid annual mileage';
    }
    return next;
  }, [annualMileageRate, make, mileage, model, year]);

  const onSave = useCallback(async () => {
    if (saving || !car) return;
    if (Object.keys(errors).length > 0) {
      setSaveError('Please fix the highlighted errors.');
      return;
    }

    setSaving(true);
    setSaveError(null);
    try {
      await updateCar(car.id, {
        make: make.trim(),
        model: model.trim(),
        year: Number(year.trim()),
        fuel_type: fuelType,
        transmission,
        drivetrain,
        mileage: mileage ? Number(mileage) : null,
        annual_mileage_rate: annualMileageRate ? Number(annualMileageRate) : null,
        last_service_date: lastService,
        tyre_date: tyreDate,
        nct_mot_due: nctDate,
      });
      router.back();
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Save failed');
    } finally {
      setSaving(false);
    }
  }, [
    annualMileageRate,
    car,
    drivetrain,
    errors,
    fuelType,
    lastService,
    make,
    mileage,
    model,
    nctDate,
    router,
    saving,
    transmission,
    tyreDate,
    year,
  ]);

  const onDelete = useCallback(() => {
    if (!car) return;
    Alert.alert(
      'Delete car?',
      `This will permanently remove your ${car.make} ${car.model}. This cannot be undone.`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Delete',
          style: 'destructive',
          onPress: async () => {
            try {
              await deleteCar(car.id);
              await clearActiveCarId();
              router.replace('/(onboarding)/basics');
            } catch (err) {
              Alert.alert('Error', err instanceof Error ? err.message : 'Delete failed');
            }
          },
        },
      ],
    );
  }, [car, router]);

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color={COLORS.free} />
      </View>
    );
  }

  if (loadError) {
    return (
      <View style={styles.center}>
        <Text style={styles.errorText}>{loadError}</Text>
      </View>
    );
  }

  return (
    <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
        {saveError ? <Text style={styles.errorBanner}>{saveError}</Text> : null}

        <Field label="Make" value={make} onChange={setMake} error={errors['make']} />
        <Field label="Model" value={model} onChange={setModel} error={errors['model']} />
        <Field label="Year" value={year} onChange={setYear} keyboardType="number-pad" maxLength={4} error={errors['year']} />

        <View style={styles.field}>
          <Text style={styles.fieldLabel}>Fuel type</Text>
          <View style={styles.segmented}>
            {FUEL_TYPES.map((option) => (
              <Pressable
                key={option}
                style={[styles.segment, fuelType === option && styles.segmentActive]}
                onPress={() => setFuelType(option)}
              >
                <Text style={[styles.segmentText, fuelType === option && styles.segmentTextActive]}>
                  {FUEL_LABELS[option]}
                </Text>
              </Pressable>
            ))}
          </View>
        </View>

        <View style={styles.field}>
          <Text style={styles.fieldLabel}>Transmission</Text>
          <Text style={styles.fieldHint}>Optional - tap again to clear</Text>
          <View style={styles.segmented}>
            {TRANSMISSIONS.map((option) => {
              const active = transmission === option;
              return (
                <Pressable
                  key={option}
                  style={[styles.segment, active && styles.segmentActive]}
                  onPress={() => setTransmission(active ? null : option)}
                >
                  <Text style={[styles.segmentText, active && styles.segmentTextActive]}>
                    {TRANSMISSION_LABELS[option]}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>

        <View style={styles.field}>
          <Text style={styles.fieldLabel}>Drivetrain</Text>
          <Text style={styles.fieldHint}>Optional - tap again to clear</Text>
          <View style={styles.segmented}>
            {DRIVETRAINS.map((option) => {
              const active = drivetrain === option;
              return (
                <Pressable
                  key={option}
                  style={[styles.segment, active && styles.segmentActive]}
                  onPress={() => setDrivetrain(active ? null : option)}
                >
                  <Text style={[styles.segmentText, active && styles.segmentTextActive]}>
                    {DRIVETRAIN_LABELS[option]}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>

        <Field
          label="Mileage"
          value={mileage}
          onChange={setMileage}
          keyboardType="number-pad"
          hint="Optional - Keeping this up to date improves your maintenance reminders."
          error={errors['mileage']}
        />
        <Field
          label="Roughly how many miles a year?"
          value={annualMileageRate}
          onChange={setAnnualMileageRate}
          keyboardType="number-pad"
          hint="Optional - Defaults to ~8,000"
          maxLength={6}
          error={errors['annual_mileage_rate']}
        />

        <DatePickerField
          label="Last service date"
          hint="Optional"
          value={lastService}
          onChange={setLastService}
          minimumDate={new Date(1980, 0, 1)}
          maximumDate={new Date()}
        />
        <DatePickerField
          label="Last tyre change"
          hint="Optional"
          value={tyreDate}
          onChange={setTyreDate}
          minimumDate={new Date(1980, 0, 1)}
          maximumDate={new Date()}
        />
        <DatePickerField
          label="NCT / MOT due"
          hint="Optional"
          value={nctDate}
          onChange={setNctDate}
          minimumDate={new Date(1980, 0, 1)}
        />

        <Pressable style={[styles.saveBtn, saving && styles.btnDisabled]} onPress={() => void onSave()} disabled={saving} accessibilityRole="button">
          <Text style={styles.saveBtnText}>{saving ? 'Saving...' : 'Save'}</Text>
        </Pressable>

        <Pressable style={styles.deleteBtn} onPress={onDelete} accessibilityRole="button">
          <Text style={styles.deleteBtnText}>Delete car</Text>
        </Pressable>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: COLORS.bgPrimary },
  container: { padding: SPACING.lg, gap: SPACING.md, paddingBottom: SPACING.xl },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  errorBanner: {
    backgroundColor: '#FEE2E2',
    color: COLORS.danger,
    borderRadius: 8,
    padding: SPACING.sm,
    fontSize: 14,
  },
  errorText: { color: COLORS.danger, fontSize: 15 },
  field: { gap: SPACING.xs },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary },
  fieldHint: { fontSize: 12, color: COLORS.textSecondary },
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
  fieldError: { fontSize: 12, color: COLORS.danger },
  segmented: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm },
  segment: {
    paddingVertical: SPACING.sm,
    paddingHorizontal: SPACING.md,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: '#D1D5DB',
  },
  segmentActive: { backgroundColor: COLORS.free, borderColor: COLORS.free },
  segmentText: { fontSize: 14, color: COLORS.textPrimary },
  segmentTextActive: { color: '#fff', fontWeight: '600' },
  saveBtn: {
    backgroundColor: COLORS.free,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
    marginTop: SPACING.sm,
  },
  btnDisabled: { opacity: 0.6 },
  saveBtnText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  deleteBtn: {
    borderWidth: 1,
    borderColor: COLORS.danger,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
  },
  deleteBtnText: { color: COLORS.danger, fontSize: 16, fontWeight: '600' },
});
