// Cross-platform date picker that stores values as ISO YYYY-MM-DD strings
// so they round-trip cleanly with the backend.
import { useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import DateTimePicker, {
  type DateTimePickerEvent,
} from '@react-native-community/datetimepicker';

import { COLORS, SPACING } from '@/lib/constants';

const ISO_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

function parseISO(s: string | null | undefined): Date | null {
  if (!s) return null;
  const m = ISO_RE.exec(s);
  if (!m) return null;
  // Local-time construction avoids the UTC offset bug from `new Date("YYYY-MM-DD")`.
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return Number.isNaN(d.getTime()) ? null : d;
}

function toISO(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function formatDisplay(d: Date): string {
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

export type DatePickerFieldProps = {
  label: string;
  hint?: string;
  value: string | null;
  onChange: (val: string | null) => void;
  minimumDate?: Date;
  maximumDate?: Date;
  error?: string | null;
  placeholder?: string;
};

export function DatePickerField({
  label,
  hint,
  value,
  onChange,
  minimumDate,
  maximumDate,
  error,
  placeholder = 'Select date',
}: DatePickerFieldProps) {
  const [open, setOpen] = useState(false);
  const parsed = parseISO(value);

  const handleChange = (event: DateTimePickerEvent, date?: Date) => {
    if (Platform.OS === 'android') setOpen(false);
    if (event.type === 'dismissed') return;
    if (date) onChange(toISO(date));
  };

  return (
    <View>
      <Text style={styles.label}>{label}</Text>
      {hint ? <Text style={styles.hint}>{hint}</Text> : null}

      <View style={styles.row}>
        <Pressable
          onPress={() => setOpen(true)}
          style={[styles.input, error ? styles.inputError : null, styles.inputFlex]}
          accessibilityRole="button"
          accessibilityLabel={`${label}, ${parsed ? formatDisplay(parsed) : 'no date selected'}`}
        >
          <Text style={parsed ? styles.value : styles.placeholder}>
            {parsed ? formatDisplay(parsed) : placeholder}
          </Text>
        </Pressable>
        {parsed ? (
          <Pressable
            onPress={() => {
              setOpen(false);
              onChange(null);
            }}
            style={styles.clearBtn}
            accessibilityRole="button"
            accessibilityLabel={`Clear ${label}`}
          >
            <Text style={styles.clearText}>Clear</Text>
          </Pressable>
        ) : null}
      </View>

      {open ? (
        <View style={Platform.OS === 'ios' ? styles.iosPickerWrap : undefined}>
          <DateTimePicker
            value={parsed ?? maximumDate ?? new Date()}
            mode="date"
            display={Platform.OS === 'ios' ? 'inline' : 'default'}
            minimumDate={minimumDate}
            maximumDate={maximumDate}
            onChange={handleChange}
          />
          {Platform.OS === 'ios' ? (
            <Pressable
              onPress={() => setOpen(false)}
              style={styles.iosDoneBtn}
              accessibilityRole="button"
            >
              <Text style={styles.iosDoneText}>Done</Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}

      {error ? <Text style={styles.errorText}>{error}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  label: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary },
  hint: { fontSize: 12, color: COLORS.textSecondary, marginBottom: SPACING.xs },
  row: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm },
  input: {
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    paddingVertical: SPACING.sm + 4,
    paddingHorizontal: SPACING.md,
    minHeight: 48,
    justifyContent: 'center',
  },
  inputFlex: { flex: 1 },
  inputError: { borderColor: COLORS.danger },
  value: { fontSize: 16, color: COLORS.textPrimary },
  placeholder: { fontSize: 16, color: COLORS.textSecondary },
  clearBtn: { paddingVertical: SPACING.sm, paddingHorizontal: SPACING.sm },
  clearText: { color: COLORS.free, fontSize: 14, fontWeight: '600' },
  iosPickerWrap: {
    marginTop: SPACING.sm,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 8,
    padding: SPACING.sm,
    gap: SPACING.sm,
  },
  iosDoneBtn: { alignSelf: 'flex-end', paddingVertical: SPACING.xs, paddingHorizontal: SPACING.md },
  iosDoneText: { color: COLORS.free, fontSize: 15, fontWeight: '600' },
  errorText: { fontSize: 12, color: COLORS.danger, marginTop: 2 },
});
