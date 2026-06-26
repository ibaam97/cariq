// Onboarding step 1: make, model, year, fuel/transmission/drivetrain.
// Fuel/transmission/drivetrain option sets and year range are filtered using
// catalogue metadata for the selected make+model when available.
import { useMemo, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useRouter } from 'expo-router';

import SearchableDropdown from '@/components/SearchableDropdown';
import { COLORS, SPACING } from '@/lib/constants';
import {
  useMakes,
  useModelDetails,
  useModelsForMake,
} from '@/hooks/useVehicleCatalogue';
import {
  DRIVETRAINS,
  DRIVETRAIN_LABELS,
  FUEL_LABELS,
  FUEL_TYPES,
  TRANSMISSIONS,
  TRANSMISSION_LABELS,
} from '@/services/cars';
import type { Drivetrain, FuelType, Transmission } from '@/types/cars';

const CURRENT_YEAR = new Date().getFullYear();
const MIN_YEAR = 1980;
const MAX_YEAR = CURRENT_YEAR + 1;

// Shared context — passed via router.push params to service-info → review.
export type BasicsData = {
  make: string;
  model: string;
  year: string;
  fuel_type: FuelType;
  transmission?: Transmission;
  drivetrain?: Drivetrain;
};

export default function BasicsScreen() {
  const router = useRouter();
  const { makes, loading: makesLoading, error: makesError } = useMakes();
  const [make, setMake] = useState<string | null>(null);
  const [model, setModel] = useState<string | null>(null);
  const [year, setYear] = useState<string | null>(null);
  const [fuelType, setFuelType] = useState<FuelType | null>(null);
  const [transmission, setTransmission] = useState<Transmission | null>(null);
  const [drivetrain, setDrivetrain] = useState<Drivetrain | null>(null);
  const [touched, setTouched] = useState(false);
  const { models, loading: modelsLoading, error: modelsError } = useModelsForMake(make);
  const { details, loading: detailsLoading } = useModelDetails(make, model);

  // Year range: clamp to catalogue production span if known, otherwise 1980..next year.
  const yearOptions = useMemo(() => {
    const start = Math.max(MIN_YEAR, details?.production_start_year ?? MIN_YEAR);
    const end = Math.min(MAX_YEAR, details?.production_end_year ?? MAX_YEAR);
    const years: string[] = [];
    for (let y = end; y >= start; y -= 1) years.push(String(y));
    return years;
  }, [details]);

  // Filter option lists to what the catalogue knows for this model, fall back
  // to the full enum so the user always has at least one choice.
  const fuelOptions: FuelType[] = useMemo(() => {
    const fromCatalogue = details?.fuel_types?.filter((f) => FUEL_TYPES.includes(f)) ?? [];
    return fromCatalogue.length > 0 ? fromCatalogue : FUEL_TYPES;
  }, [details]);
  const transmissionOptions: Transmission[] = useMemo(() => {
    const fromCatalogue =
      details?.transmission_options?.filter((t) => TRANSMISSIONS.includes(t)) ?? [];
    return fromCatalogue.length > 0 ? fromCatalogue : TRANSMISSIONS;
  }, [details]);
  const drivetrainOptions: Drivetrain[] = useMemo(() => {
    const fromCatalogue =
      details?.drivetrain_options?.filter((d) => DRIVETRAINS.includes(d)) ?? [];
    return fromCatalogue.length > 0 ? fromCatalogue : DRIVETRAINS;
  }, [details]);

  // If the previously chosen fuel/transmission/drivetrain is no longer valid
  // for the newly selected model, clear it so the user is forced to re-pick.
  // handleMakeChange / handleModelChange already reset these, so we only need
  // to guard against the catalogue arriving *after* a selection — derive an
  // "effective" value that drops anything not in the current option set.
  const effectiveFuel = fuelType && fuelOptions.includes(fuelType) ? fuelType : null;
  const effectiveTransmission =
    transmission && transmissionOptions.includes(transmission) ? transmission : null;
  const effectiveDrivetrain =
    drivetrain && drivetrainOptions.includes(drivetrain) ? drivetrain : null;
  const effectiveYear = year && yearOptions.includes(year) ? year : null;

  const handleNext = () => {
    setTouched(true);
    if (!make || !model || !effectiveYear || !effectiveFuel) return;

    const params: Record<string, string> = {
      make,
      model,
      year: effectiveYear,
      fuel_type: effectiveFuel,
    };
    if (effectiveTransmission) params['transmission'] = effectiveTransmission;
    if (effectiveDrivetrain) params['drivetrain'] = effectiveDrivetrain;

    router.push({ pathname: '/(onboarding)/service-info', params });
  };

  const handleMakeChange = (val: string) => {
    setMake(val);
    setModel(null);
    setYear(null);
    setFuelType(null);
    setTransmission(null);
    setDrivetrain(null);
  };

  const handleModelChange = (val: string) => {
    setModel(val);
    setYear(null);
    setFuelType(null);
    setTransmission(null);
    setDrivetrain(null);
  };

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
        <ProgressBar step={1} />

        <Text style={styles.heading}>Tell us about your car</Text>
        <Text style={styles.sub}>We use this to personalise advice and reminders.</Text>

        <View style={styles.form}>
          <SearchableDropdown
            label="Make"
            options={makes}
            value={make}
            onChange={handleMakeChange}
            placeholder={makesLoading ? 'Loading…' : 'Select make'}
            disabled={makesLoading}
          />
          {makesError && <Text style={styles.fieldError}>{makesError}</Text>}
          {touched && !make && <Text style={styles.fieldError}>Make is required</Text>}

          <SearchableDropdown
            label="Model"
            options={models}
            value={model}
            onChange={handleModelChange}
            placeholder={modelsLoading ? 'Loading…' : make ? 'Select model' : 'Select make first'}
            disabled={!make || modelsLoading}
          />
          {modelsError && <Text style={styles.fieldError}>{modelsError}</Text>}
          {touched && make && !model && <Text style={styles.fieldError}>Model is required</Text>}

          <SearchableDropdown
            label="Year"
            options={yearOptions}
            value={effectiveYear}
            onChange={setYear}
            placeholder={
              detailsLoading
                ? 'Loading…'
                : model
                  ? `Select year (${yearOptions[yearOptions.length - 1]}–${yearOptions[0]})`
                  : 'Select model first'
            }
            disabled={!model || detailsLoading || yearOptions.length === 0}
          />
          {touched && !effectiveYear && <Text style={styles.fieldError}>Year is required</Text>}

          <OptionGroup<FuelType>
            label="Fuel type"
            hint={details && fuelOptions !== FUEL_TYPES ? 'Filtered for this model' : null}
            options={fuelOptions}
            labels={FUEL_LABELS}
            value={effectiveFuel}
            onChange={setFuelType}
          />
          {touched && !effectiveFuel && <Text style={styles.fieldError}>Fuel type is required</Text>}

          <OptionGroup<Transmission>
            label="Transmission (optional)"
            hint={
              details && transmissionOptions !== TRANSMISSIONS ? 'Filtered for this model' : null
            }
            options={transmissionOptions}
            labels={TRANSMISSION_LABELS}
            value={effectiveTransmission}
            onChange={setTransmission}
            allowClear
          />

          <OptionGroup<Drivetrain>
            label="Drivetrain (optional)"
            hint={details && drivetrainOptions !== DRIVETRAINS ? 'Filtered for this model' : null}
            options={drivetrainOptions}
            labels={DRIVETRAIN_LABELS}
            value={effectiveDrivetrain}
            onChange={setDrivetrain}
            allowClear
          />
        </View>

        <Pressable style={styles.button} onPress={handleNext} accessibilityRole="button">
          <Text style={styles.buttonText}>Next</Text>
        </Pressable>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

type OptionGroupProps<T extends string> = {
  label: string;
  hint: string | null;
  options: T[];
  labels: Record<T, string>;
  value: T | null;
  onChange: (val: T | null) => void;
  allowClear?: boolean;
};

function OptionGroup<T extends string>({
  label,
  hint,
  options,
  labels,
  value,
  onChange,
  allowClear,
}: OptionGroupProps<T>) {
  return (
    <View>
      <Text style={styles.fieldLabel}>{label}</Text>
      {hint && <Text style={styles.fieldHint}>{hint}</Text>}
      <View style={styles.segmented}>
        {options.map((opt) => {
          const active = value === opt;
          return (
            <Pressable
              key={opt}
              style={[styles.segment, active && styles.segmentActive]}
              onPress={() => onChange(allowClear && active ? null : opt)}
              accessibilityRole="button"
              accessibilityState={{ selected: active }}
            >
              <Text style={[styles.segmentText, active && styles.segmentTextActive]}>
                {labels[opt]}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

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

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: COLORS.bgPrimary },
  container: { padding: SPACING.lg, gap: SPACING.lg, paddingBottom: SPACING.xl },
  heading: { fontSize: 26, fontWeight: '700', color: COLORS.textPrimary },
  sub: { fontSize: 15, color: COLORS.textSecondary, marginTop: -SPACING.sm },
  form: { gap: SPACING.lg },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary, marginBottom: SPACING.xs },
  fieldHint: { fontSize: 12, color: COLORS.textSecondary, marginTop: -SPACING.xs, marginBottom: SPACING.xs },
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
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: '#D1D5DB',
  },
  dotActive: { backgroundColor: COLORS.free },
  label: { fontSize: 13, color: COLORS.textSecondary, marginLeft: SPACING.xs },
});
