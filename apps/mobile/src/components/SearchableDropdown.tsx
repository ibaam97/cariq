// Searchable dropdown backed by a modal with a filtered list.
// Uses plain RN components and theme tokens — no third-party UI lib.

import { useMemo, useState } from 'react';
import {
  FlatList,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { COLORS, SPACING } from '@/lib/constants';

type Props = {
  label: string;
  options: string[];
  value: string | null;
  onChange: (value: string) => void;
  placeholder?: string;
  disabled?: boolean;
};

export default function SearchableDropdown({
  label,
  options,
  value,
  onChange,
  placeholder = 'Select…',
  disabled = false,
}: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');

  const filtered = useMemo(
    () =>
      query.trim()
        ? options.filter((o) => o.toLowerCase().includes(query.toLowerCase()))
        : options,
    [options, query],
  );

  const select = (opt: string) => {
    onChange(opt);
    setOpen(false);
    setQuery('');
  };

  return (
    <View style={styles.wrapper}>
      <Text style={styles.label}>{label}</Text>
      <Pressable
        style={[styles.trigger, disabled && styles.triggerDisabled]}
        onPress={() => !disabled && setOpen(true)}
        accessibilityRole="button"
        accessibilityLabel={`${label}: ${value ?? placeholder}`}
      >
        <Text style={[styles.triggerText, !value && styles.placeholder]}>
          {value ?? placeholder}
        </Text>
        <Text style={styles.chevron}>▾</Text>
      </Pressable>

      <Modal visible={open} animationType="slide" transparent onRequestClose={() => setOpen(false)}>
        <KeyboardAvoidingView
          style={styles.overlay}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <View style={styles.sheet}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetTitle}>{label}</Text>
              <Pressable onPress={() => { setOpen(false); setQuery(''); }} accessibilityRole="button" accessibilityLabel="Close">
                <Text style={styles.closeBtn}>✕</Text>
              </Pressable>
            </View>

            <TextInput
              style={styles.search}
              placeholder="Search…"
              placeholderTextColor={COLORS.textSecondary}
              value={query}
              onChangeText={setQuery}
              autoFocus
              autoCorrect={false}
              clearButtonMode="while-editing"
            />

            {filtered.length === 0 ? (
              <View style={styles.empty}>
                <Text style={styles.emptyText}>
                  No matches — check spelling or contact support to add this option
                </Text>
              </View>
            ) : (
              <FlatList
                data={filtered}
                keyExtractor={(item) => item}
                keyboardShouldPersistTaps="handled"
                renderItem={({ item }) => (
                  <Pressable
                    style={[styles.option, item === value && styles.optionSelected]}
                    onPress={() => select(item)}
                  >
                    <Text style={[styles.optionText, item === value && styles.optionTextSelected]}>
                      {item}
                    </Text>
                  </Pressable>
                )}
              />
            )}
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: SPACING.xs },
  label: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary },
  trigger: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    paddingVertical: SPACING.sm + 4,
    paddingHorizontal: SPACING.md,
    backgroundColor: COLORS.bgPrimary,
  },
  triggerDisabled: { backgroundColor: COLORS.bgSecondary, opacity: 0.6 },
  triggerText: { fontSize: 16, color: COLORS.textPrimary },
  placeholder: { color: COLORS.textSecondary },
  chevron: { fontSize: 16, color: COLORS.textSecondary },
  overlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.4)',
    justifyContent: 'flex-end',
  },
  sheet: {
    backgroundColor: COLORS.bgPrimary,
    borderTopLeftRadius: 16,
    borderTopRightRadius: 16,
    maxHeight: '75%',
    paddingBottom: SPACING.xl,
  },
  sheetHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.md,
    borderBottomWidth: 1,
    borderBottomColor: '#E5E7EB',
  },
  sheetTitle: { fontSize: 16, fontWeight: '600', color: COLORS.textPrimary },
  closeBtn: { fontSize: 18, color: COLORS.textSecondary, padding: SPACING.xs },
  search: {
    margin: SPACING.md,
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    paddingVertical: SPACING.sm,
    paddingHorizontal: SPACING.md,
    fontSize: 16,
    color: COLORS.textPrimary,
  },
  empty: { padding: SPACING.lg, alignItems: 'center' },
  emptyText: { color: COLORS.textSecondary, textAlign: 'center', fontSize: 14 },
  option: {
    paddingVertical: SPACING.sm + 4,
    paddingHorizontal: SPACING.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#E5E7EB',
  },
  optionSelected: { backgroundColor: '#F0FDF4' },
  optionText: { fontSize: 16, color: COLORS.textPrimary },
  optionTextSelected: { color: COLORS.free, fontWeight: '600' },
});
