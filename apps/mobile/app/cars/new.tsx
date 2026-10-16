// Add-car form. Mirrors CarCreate on the backend.
import { useMemo, useReducer, useState } from 'react';
import {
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
import { useRouter } from 'expo-router';

import SearchableDropdown from '@/components/SearchableDropdown';
import { ConfirmDatesStep } from '@/features/cars/onboarding/ConfirmDatesStep';
import { ConfirmVehicleStep } from '@/features/cars/onboarding/ConfirmVehicleStep';
import { RegLookupStep } from '@/features/cars/onboarding/RegLookupStep';
import {
  getCarCreatePayload,
  getTickedSchedules,
  initialRegLookupState,
  regLookupStateReducer,
  type LegalDateKey,
} from '@/features/cars/onboarding/regLookupState';
import {
  useMakes,
  useModelDetails,
  useModelsForMake,
} from '@/hooks/useVehicleCatalogue';
import { COLORS, SPACING } from '@/lib/constants';
import { saveActiveCarId } from '@/services/auth';
import {
  createCar,
  DRIVETRAINS,
  DRIVETRAIN_LABELS,
  FUEL_LABELS,
  FUEL_TYPES,
  TRANSMISSIONS,
  TRANSMISSION_LABELS,
  type FuelType,
} from '@/services/cars';
import { bulkCreateCarMaintenance } from '@/services/maintenance';
import { lookupVehicle } from '@/services/vehicleLookup';
import type { Drivetrain, Transmission } from '@/types/cars';

const CURRENT_YEAR = new Date().getFullYear();
const MIN_YEAR = 1980;
const MAX_YEAR = CURRENT_YEAR + 1;
const MAX_MILEAGE = 1_000_000;
const INT_RE = /^\d+$/;

type FieldKey = 'make' | 'model' | 'year' | 'mileage';
type Errors = Partial<Record<FieldKey, string>>;

function validate(values: {
  make: string;
  model: string;
  year: string;
  mileage: string;
}): Errors {
  const errors: Errors = {};

  if (!values.make) errors.make = 'Required';
  if (!values.model) errors.model = 'Required';

  const yearStr = values.year.trim();
  if (!yearStr) {
    errors.year = 'Required';
  } else if (!INT_RE.test(yearStr)) {
    errors.year = 'Numbers only';
  } else {
    const y = Number(yearStr);
    if (y < MIN_YEAR || y > MAX_YEAR) errors.year = `Must be ${MIN_YEAR}–${MAX_YEAR}`;
  }

  const mileageStr = values.mileage.trim();
  if (mileageStr) {
    if (!INT_RE.test(mileageStr)) {
      errors.mileage = 'Numbers only';
    } else {
      const m = Number(mileageStr);
      if (m > MAX_MILEAGE) errors.mileage = `Max ${MAX_MILEAGE.toLocaleString()}`;
    }
  }

  return errors;
}

export default function NewCarScreen() {
  const router = useRouter();

  // Reg lookup state
  const [lookupState, dispatch] = useReducer(regLookupStateReducer, initialRegLookupState);
  const [creatingFromLookup, setCreatingFromLookup] = useState(false);

  // Manual car form state
  const { makes, loading: makesLoading, error: makesError } = useMakes();
  const [make, setMake] = useState<string | null>(null);
  const [model, setModel] = useState<string | null>(null);
  const [year, setYear] = useState<string | null>(null);
  const [mileage, setMileage] = useState('');
  const [annualMileageRate, setAnnualMileageRate] = useState('');
  const [fuelType, setFuelType] = useState<FuelType | null>(null);
  const [transmission, setTransmission] = useState<Transmission | null>(null);
  const [drivetrain, setDrivetrain] = useState<Drivetrain | null>(null);
  const [touched, setTouched] = useState<Partial<Record<FieldKey, boolean>>>({});
  const [submitting, setSubmitting] = useState(false);
  const { models, loading: modelsLoading, error: modelsError } = useModelsForMake(make);
  const { details, loading: detailsLoading } = useModelDetails(make, model);

  const yearOptions = useMemo(() => {
    const start = Math.max(MIN_YEAR, details?.production_start_year ?? MIN_YEAR);
    const end = Math.min(MAX_YEAR, details?.production_end_year ?? MAX_YEAR);
    const years: string[] = [];
    for (let y = end; y >= start; y -= 1) years.push(String(y));
    return years;
  }, [details]);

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
    const fromCatalogue = details?.drivetrain_options?.filter((d) => DRIVETRAINS.includes(d)) ?? [];
    return fromCatalogue.length > 0 ? fromCatalogue : DRIVETRAINS;
  }, [details]);

  const effectiveYear = year && yearOptions.includes(year) ? year : null;
  const effectiveFuel = fuelType && fuelOptions.includes(fuelType) ? fuelType : null;

  const errors = useMemo(
    () => validate({ make: make ?? '', model: model ?? '', year: effectiveYear ?? '', mileage }),
    [make, model, year, mileage],
  );
  const isValid = Object.keys(errors).length === 0;
  const touchField = (key: FieldKey) => setTouched((t) => ({ ...t, [key]: true }));
  const errFor = (key: FieldKey): string | null => (touched[key] ? errors[key] ?? null : null);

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

  // Reg Lookup Handlers
  const handleLookupSubmit = async () => {
    if (!lookupState.regInput.trim() || lookupState.loading) return;
    dispatch({ type: 'SUBMIT_LOOKUP' });
    try {
      const response = await lookupVehicle(lookupState.regInput.trim());
      if ('reason' in response) {
        dispatch({ type: 'LOOKUP_UNAVAILABLE', unavailable: response });
      } else {
        dispatch({ type: 'LOOKUP_SUCCESS', result: response });
      }
    } catch {
      dispatch({
        type: 'LOOKUP_UNAVAILABLE',
        unavailable: { reason: 'lookup_failed' },
      });
    }
  };

  const createCarFromLookupWithSchedules = async (
    tickedSchedules: Array<{ type: LegalDateKey; known_next_due_date: string }>
  ) => {
    if (!lookupState.lookupResult || creatingFromLookup) return;
    setCreatingFromLookup(true);
    try {
      const payload = getCarCreatePayload(lookupState.lookupResult, lookupState.mileageInput);
      const car = await createCar(payload);
      await saveActiveCarId(car.id);

      // Step 5 — Do NOT persist the reg on the car
      // The reg is used for the lookup and then dropped. It is personal data with no
      // current use, and the share card already excludes it deliberately.
      // The vehicle_lookups cache retains it if the Phase-2 buying assistant needs history.

      if (tickedSchedules.length > 0) {
        try {
          await bulkCreateCarMaintenance(car.id, tickedSchedules);
        } catch {
          // If bulk call fails, the CAR still exists — surface schedule failure separately
          Alert.alert(
            'Car created',
            'Your car was saved, but we could not set up your reminders automatically. You can add them from the Schedules view.'
          );
        }
      }

      router.replace({ pathname: '/maintenance/suggested', params: { carId: car.id } });
    } catch (err) {
      Alert.alert('Could not add car', (err as Error).message);
    } finally {
      setCreatingFromLookup(false);
    }
  };

  const handleConfirmVehicle = async () => {
    if (!lookupState.lookupResult) return;
    // Step 3 — BRANCH ON has_legal_dates
    if (lookupState.lookupResult.has_legal_dates) {
      dispatch({ type: 'CONFIRM_VEHICLE' });
    } else {
      // If has_legal_dates is false: SKIP dates step entirely and create car directly
      await createCarFromLookupWithSchedules([]);
    }
  };

  const handleConfirmDates = async () => {
    const ticked = getTickedSchedules(lookupState);
    await createCarFromLookupWithSchedules(ticked);
  };

  const handleSkipDates = async () => {
    await createCarFromLookupWithSchedules([]);
  };

  const submit = async () => {
    setTouched({ make: true, model: true, year: true, mileage: true });
    if (!isValid || !make || !model || !effectiveYear || !effectiveFuel || submitting) return;
    setSubmitting(true);
    try {
      const car = await createCar({
        make,
        model,
        year: Number(effectiveYear),
        fuel_type: effectiveFuel,
        transmission,
        drivetrain,
        mileage: mileage.trim() ? Number(mileage.trim()) : null,
        ...(annualMileageRate.trim()
          ? { annual_mileage_rate: Number(annualMileageRate.trim()) }
          : {}),
      });
      await saveActiveCarId(car.id);
      router.replace({ pathname: '/maintenance/suggested', params: { carId: car.id } });
    } catch (err) {
      Alert.alert('Could not add car', (err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  // Render steps
  if (lookupState.step === 'input') {
    return (
      <KeyboardAvoidingView
        style={styles.container}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView contentContainerStyle={styles.form} keyboardShouldPersistTaps="handled">
          <RegLookupStep
            regInput={lookupState.regInput}
            loading={lookupState.loading}
            unavailableReason={lookupState.unavailableReason}
            onChangeReg={(reg) => dispatch({ type: 'SET_REG', reg })}
            onSubmit={handleLookupSubmit}
            onManualEntry={() => dispatch({ type: 'MANUAL_ENTRY' })}
          />
        </ScrollView>
      </KeyboardAvoidingView>
    );
  }

  if (lookupState.step === 'confirm_vehicle' && lookupState.lookupResult) {
    return (
      <KeyboardAvoidingView
        style={styles.container}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView contentContainerStyle={styles.form} keyboardShouldPersistTaps="handled">
          <ConfirmVehicleStep
            result={lookupState.lookupResult}
            mileageInput={lookupState.mileageInput}
            onChangeMileage={(mileage) => dispatch({ type: 'SET_MILEAGE', mileage })}
            onConfirm={handleConfirmVehicle}
            onManualEntry={() => dispatch({ type: 'MANUAL_ENTRY' })}
          />
        </ScrollView>
      </KeyboardAvoidingView>
    );
  }

  if (lookupState.step === 'confirm_dates') {
    return (
      <KeyboardAvoidingView
        style={styles.container}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView contentContainerStyle={styles.form} keyboardShouldPersistTaps="handled">
          <ConfirmDatesStep
            dates={lookupState.dates}
            dataAgeWarning={lookupState.lookupResult?.data_age_warning ?? false}
            creating={creatingFromLookup}
            onToggleDate={(key) => dispatch({ type: 'TOGGLE_DATE', key })}
            onUpdateDate={(key, date) => dispatch({ type: 'UPDATE_DATE', key, date })}
            onConfirmPastDate={(key) => dispatch({ type: 'CONFIRM_PAST_DATE', key })}
            onConfirm={handleConfirmDates}
            onSkip={handleSkipDates}
          />
        </ScrollView>
      </KeyboardAvoidingView>
    );
  }

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView contentContainerStyle={styles.form} keyboardShouldPersistTaps='handled'>
        <Field label='Make' error={errFor('make')}>
          <SearchableDropdown
            label=''
            options={makes}
            value={make}
            onChange={handleMakeChange}
            placeholder={makesLoading ? 'Loading…' : 'Select make'}
            disabled={makesLoading}
          />
        </Field>
        {makesError && <Text style={styles.errorText}>{makesError}</Text>}

        <Field label='Model' error={errFor('model')}>
          <SearchableDropdown
            label=''
            options={models}
            value={model}
            onChange={handleModelChange}
            placeholder={modelsLoading ? 'Loading…' : make ? 'Select model' : 'Select make first'}
            disabled={!make || modelsLoading}
          />
        </Field>
        {modelsError && <Text style={styles.errorText}>{modelsError}</Text>}

        <Field label={`Year (${MIN_YEAR}–${MAX_YEAR})`} error={errFor('year')}>
          <SearchableDropdown
            label=''
            options={yearOptions}
            value={effectiveYear}
            onChange={setYear}
            placeholder={
              detailsLoading
                ? 'Loading…'
                : model
                  ? 'Select year'
                  : 'Select model first'
            }
            disabled={!model || detailsLoading || yearOptions.length === 0}
          />
        </Field>

        <Field label='Mileage (optional)' error={errFor('mileage')}>
          <TextInput
            style={[styles.input, errFor('mileage') ? styles.inputError : null]}
            value={mileage}
            onChangeText={setMileage}
            onBlur={() => touchField('mileage')}
            placeholder='48000'
            keyboardType='number-pad'
            maxLength={7}
          />
        </Field>
        <Text style={styles.helperText}>Keeping this up to date improves your maintenance reminders.</Text>

        <Field label='Roughly how many miles a year? (optional)'>
          <TextInput
            style={styles.input}
            value={annualMileageRate}
            onChangeText={setAnnualMileageRate}
            placeholder='Defaults to ~8,000'
            keyboardType='number-pad'
            maxLength={6}
          />
        </Field>

        <Field label='Fuel type'>
          <View style={styles.chips}>
            {fuelOptions.map((f) => {
              const active = effectiveFuel === f;
              return (
                <Pressable
                  key={f}
                  onPress={() => setFuelType(f)}
                  style={[styles.chip, active && styles.chipActive]}
                >
                  <Text style={[styles.chipText, active && styles.chipTextActive]}>
                    {FUEL_LABELS[f]}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </Field>
        {touched.make && !effectiveFuel && <Text style={styles.errorText}>Fuel type is required</Text>}

        <Field label='Transmission (optional)'>
          <View style={styles.chips}>
            {transmissionOptions.map((t) => {
              const active = transmission === t;
              return (
                <Pressable
                  key={t}
                  onPress={() => setTransmission(active ? null : t)}
                  style={[styles.chip, active && styles.chipActive]}
                >
                  <Text style={[styles.chipText, active && styles.chipTextActive]}>
                    {TRANSMISSION_LABELS[t]}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </Field>

        <Field label='Drivetrain (optional)'>
          <View style={styles.chips}>
            {drivetrainOptions.map((d) => {
              const active = drivetrain === d;
              return (
                <Pressable
                  key={d}
                  onPress={() => setDrivetrain(active ? null : d)}
                  style={[styles.chip, active && styles.chipActive]}
                >
                  <Text style={[styles.chipText, active && styles.chipTextActive]}>
                    {DRIVETRAIN_LABELS[d]}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </Field>

        <Pressable
          style={[styles.cta, (!isValid || !effectiveFuel || submitting) && styles.ctaDisabled]}
          disabled={!isValid || !effectiveFuel || submitting}
          onPress={submit}
        >
          <Text style={styles.ctaText}>{submitting ? '…' : 'Save'}</Text>
        </Pressable>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function Field({
  label,
  error,
  children,
}: {
  label: string;
  error?: string | null;
  children: React.ReactNode;
}) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      {children}
      {error ? <Text style={styles.errorText}>{error}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#fff' },
  form: { padding: 16, gap: 16 },
  field: { gap: 6 },
  label: { fontSize: 12, fontWeight: '600', color: COLORS.gray, textTransform: 'uppercase' },
  input: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 12,
    fontSize: 16,
  },
  inputError: { borderColor: '#B91C1C' },
  errorText: { fontSize: 13, color: '#B91C1C' },
  helperText: { fontSize: 12, color: COLORS.gray, marginTop: -10 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: {
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: '#E5E7EB',
  },
  chipActive: { backgroundColor: COLORS.teal, borderColor: COLORS.teal },
  chipText: { fontSize: 14, color: '#111', textTransform: 'capitalize' },
  chipTextActive: { color: '#fff', fontWeight: '600' },
  cta: {
    backgroundColor: COLORS.teal,
    borderRadius: 8,
    paddingVertical: 14,
    alignItems: 'center',
    marginTop: 8,
  },
  ctaDisabled: { opacity: 0.4 },
  ctaText: { color: '#fff', fontSize: 16, fontWeight: '600' },
});
