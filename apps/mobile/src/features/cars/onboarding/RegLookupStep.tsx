import React from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { COLORS, SPACING } from '@/lib/constants';
import { getUnavailableCopy } from './regLookupState';
import type { VehicleLookupUnavailable } from '@/types/vehicleLookup';

type Props = {
  regInput: string;
  loading: boolean;
  unavailableReason: VehicleLookupUnavailable['reason'] | null;
  onChangeReg: (text: string) => void;
  onSubmit: () => void;
  onManualEntry: () => void;
};

export function RegLookupStep({
  regInput,
  loading,
  unavailableReason,
  onChangeReg,
  onSubmit,
  onManualEntry,
}: Props) {
  const errorCopy = getUnavailableCopy(unavailableReason);

  return (
    <View style={styles.container}>
      <Text style={styles.title}>What&apos;s your car&apos;s registration?</Text>
      <Text style={styles.subtitle}>
        We&apos;ll look up your vehicle details and key renewal dates automatically.
      </Text>

      <View style={styles.inputContainer}>
        <TextInput
          style={styles.regInput}
          value={regInput}
          onChangeText={onChangeReg}
          placeholder="e.g. 12D12345"
          placeholderTextColor="#9CA3AF"
          autoCapitalize="characters"
          autoCorrect={false}
          editable={!loading}
        />
      </View>

      {errorCopy ? <Text style={styles.errorText}>{errorCopy}</Text> : null}

      <Pressable
        onPress={onSubmit}
        disabled={loading || !regInput.trim()}
        style={({ pressed }) => [
          styles.submitBtn,
          (loading || !regInput.trim()) && styles.disabledBtn,
          pressed && styles.pressed,
        ]}
        accessibilityRole="button"
      >
        {loading ? (
          <ActivityIndicator color="#FFFFFF" />
        ) : (
          <Text style={styles.submitBtnText}>Find my car</Text>
        )}
      </Pressable>

      <Pressable
        onPress={onManualEntry}
        disabled={loading}
        style={({ pressed }) => [
          styles.manualBtn,
          pressed && styles.pressed,
        ]}
        accessibilityRole="button"
      >
        <Text style={styles.manualBtnText}>Enter details manually</Text>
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
  inputContainer: {
    marginBottom: SPACING.md,
  },
  regInput: {
    borderWidth: 2,
    borderColor: '#D1D5DB',
    backgroundColor: '#F9FAFB',
    borderRadius: 8,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
    fontSize: 22,
    fontWeight: '700',
    color: '#111827',
    textAlign: 'center',
    letterSpacing: 2,
  },
  errorText: {
    fontSize: 14,
    color: '#DC2626',
    marginBottom: SPACING.md,
  },
  submitBtn: {
    backgroundColor: COLORS.teal,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
    marginBottom: SPACING.sm,
  },
  submitBtnText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '600',
  },
  disabledBtn: {
    opacity: 0.5,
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
