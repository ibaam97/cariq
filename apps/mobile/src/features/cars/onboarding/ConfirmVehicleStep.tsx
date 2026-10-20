import React from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { COLORS, SPACING } from '@/lib/constants';
import type { VehicleLookupResult } from '@/types/vehicleLookup';

type Props = {
  result: VehicleLookupResult;
  mileageInput?: string;
  onChangeMileage?: (text: string) => void;
  onConfirm: () => void;
  onManualEntry: () => void;
};

// Rationale comment: a visual confirm catches a mistyped reg before it becomes a wrong car profile.
// Do NOT display the VIN. Do NOT show the reg back as a stored field.
export function ConfirmVehicleStep({
  result,
  mileageInput = '',
  onChangeMileage,
  onConfirm,
  onManualEntry,
}: Props) {
  const details = [
    { label: 'Make', value: result.make },
    { label: 'Model', value: result.model },
    { label: 'Year', value: result.year },
    { label: 'Colour', value: result.colour },
    { label: 'Fuel', value: result.fuel_type },
    { label: 'Doors', value: result.doors },
    { label: 'Transmission', value: result.transmission },
    { label: 'Engine CC', value: result.engine_cc ? `${result.engine_cc} cc` : null },
  ].filter((item) => item.value !== null && item.value !== undefined && item.value !== '');

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Is this your car?</Text>
      <Text style={styles.subtitle}>
        We found these details from your registration lookup.
      </Text>

      <View style={styles.card}>
        <Text style={styles.carName}>
          {result.year} {result.make} {result.model}
        </Text>
        {result.version ? <Text style={styles.carVersion}>{result.version}</Text> : null}

        <View style={styles.grid}>
          {details.map((item) => (
            <View key={item.label} style={styles.gridItem}>
              <Text style={styles.itemLabel}>{item.label}</Text>
              <Text style={styles.itemValue}>{String(item.value)}</Text>
            </View>
          ))}
        </View>

        {onChangeMileage ? (
          <View style={styles.mileageWrap}>
            <Text style={styles.mileageLabel}>Current mileage (optional)</Text>
            <TextInput
              style={styles.mileageInput}
              value={mileageInput}
              onChangeText={onChangeMileage}
              placeholder="e.g. 48000"
              placeholderTextColor="#9CA3AF"
              keyboardType="number-pad"
              maxLength={7}
            />
          </View>
        ) : null}
      </View>

      <Pressable
        onPress={onConfirm}
        style={({ pressed }) => [styles.confirmBtn, pressed && styles.pressed]}
        accessibilityRole="button"
      >
        <Text style={styles.confirmBtnText}>Yes, that&apos;s my car</Text>
      </Pressable>

      <Pressable
        onPress={onManualEntry}
        style={({ pressed }) => [styles.manualBtn, pressed && styles.pressed]}
        accessibilityRole="button"
      >
        <Text style={styles.manualBtnText}>No, enter manually</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingVertical: SPACING.md,
  },
  title: {
    fontSize: 20,
    fontWeight: '700',
    color: '#111827',
    marginBottom: SPACING.xs,
  },
  subtitle: {
    fontSize: 14,
    color: '#4B5563',
    marginBottom: SPACING.lg,
  },
  card: {
    backgroundColor: '#F3F4F6',
    borderRadius: 12,
    padding: SPACING.md,
    marginBottom: SPACING.lg,
  },
  carName: {
    fontSize: 18,
    fontWeight: '700',
    color: '#111827',
  },
  carVersion: {
    fontSize: 14,
    color: '#6B7280',
    marginBottom: SPACING.sm,
  },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    marginTop: SPACING.sm,
  },
  gridItem: {
    width: '50%',
    marginBottom: SPACING.sm,
  },
  mileageWrap: {
    marginTop: SPACING.sm,
    paddingTop: SPACING.sm,
    borderTopWidth: 1,
    borderTopColor: '#E5E7EB',
  },
  mileageLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: '#374151',
    marginBottom: SPACING.xs,
  },
  mileageInput: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
    fontSize: 15,
    color: '#111827',
  },
  itemLabel: {
    fontSize: 12,
    color: '#6B7280',
  },
  itemValue: {
    fontSize: 14,
    fontWeight: '600',
    color: '#111827',
  },
  confirmBtn: {
    backgroundColor: COLORS.teal,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
    marginBottom: SPACING.sm,
  },
  confirmBtnText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '600',
  },
  manualBtn: {
    paddingVertical: SPACING.sm,
    alignItems: 'center',
  },
  manualBtnText: {
    color: COLORS.teal,
    fontSize: 15,
    fontWeight: '600',
  },
  pressed: {
    opacity: 0.8,
  },
});
