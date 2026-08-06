import { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { Link, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { useSession } from '@/lib/session';
import { ApiAuthError, type CountryCode } from '@/services/auth';
import PasswordInput from '@/components/PasswordInput';

const COUNTRY_OPTIONS: Array<{ code: CountryCode; label: string }> = [
  { code: 'GB', label: 'United Kingdom' },
  { code: 'IE', label: 'Ireland' },
];

export default function RegisterScreen() {
  const router = useRouter();
  const { signUp } = useSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [country, setCountry] = useState<CountryCode | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [countryError, setCountryError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async () => {
    if (submitting) return;
    setError(null);

    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters.');
      return;
    }
    if (country === null) {
      setCountryError('Please select your country.');
      return;
    }

    setSubmitting(true);
    try {
      await signUp(email.trim(), password, country);
      router.replace('/(onboarding)/basics');
    } catch (err) {
      const message =
        err instanceof ApiAuthError
          ? err.message
          : err instanceof Error
            ? err.message
            : 'Registration failed. Please try again.';
      if (err instanceof ApiAuthError && (err.status === 400 || err.status === 422)) {
        setCountryError(message);
      } else {
        setError(message);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <View style={styles.card}>
        <Text style={styles.title}>Create account</Text>

        {error && <Text style={styles.errorBanner}>{error}</Text>}

        <TextInput
          style={styles.input}
          placeholder="Email"
          placeholderTextColor={COLORS.textSecondary}
          autoCapitalize="none"
          autoComplete="email"
          keyboardType="email-address"
          value={email}
          onChangeText={setEmail}
          editable={!submitting}
        />
        <PasswordInput
          placeholder="Password (min 8 characters)"
          placeholderTextColor={COLORS.textSecondary}
          autoComplete="new-password"
          value={password}
          onChangeText={setPassword}
          editable={!submitting}
        />
        <PasswordInput
          placeholder="Confirm password"
          placeholderTextColor={COLORS.textSecondary}
          autoComplete="new-password"
          value={confirm}
          onChangeText={setConfirm}
          editable={!submitting}
        />

        <View style={styles.countrySection}>
          <Text style={styles.countryLabel}>Country</Text>
          <Text style={styles.countryHint}>Required for the correct legal reminders and currency.</Text>
          <View style={styles.countryOptions}>
            {COUNTRY_OPTIONS.map((option) => {
              const active = country === option.code;
              return (
                <Pressable
                  key={option.code}
                  style={[styles.countryChip, active && styles.countryChipActive]}
                  onPress={() => {
                    setCountry(option.code);
                    setCountryError(null);
                  }}
                  accessibilityRole="button"
                  accessibilityLabel={option.label}
                >
                  <Text style={[styles.countryChipText, active && styles.countryChipTextActive]}>
                    {option.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
          {countryError && <Text style={styles.countryError}>{countryError}</Text>}
        </View>

        <Pressable
          style={[styles.button, submitting && styles.buttonDisabled]}
          disabled={submitting}
          onPress={submit}
          accessibilityRole="button"
        >
          <Text style={styles.buttonText}>{submitting ? 'Creating account…' : 'Register'}</Text>
        </Pressable>

        <Link href="/(auth)/login" asChild>
          <Pressable style={styles.switchLink}>
            <Text style={styles.switchText}>Already have an account? Log in</Text>
          </Pressable>
        </Link>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: 'center', padding: SPACING.lg, backgroundColor: COLORS.bgPrimary },
  card: { gap: SPACING.md },
  title: { fontSize: 28, fontWeight: '700', color: COLORS.textPrimary, marginBottom: SPACING.sm },
  countrySection: { gap: SPACING.xs },
  countryLabel: { fontSize: 14, fontWeight: '600', color: COLORS.textPrimary },
  countryHint: { fontSize: 13, color: COLORS.textSecondary },
  countryOptions: { gap: SPACING.sm },
  countryChip: {
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    paddingVertical: SPACING.sm + 2,
    paddingHorizontal: SPACING.md,
  },
  countryChipActive: {
    borderColor: COLORS.free,
    backgroundColor: '#CCFBF1',
  },
  countryChipText: { color: COLORS.textPrimary, fontSize: 15 },
  countryChipTextActive: { color: COLORS.free, fontWeight: '600' },
  countryError: { color: COLORS.danger, fontSize: 13 },
  errorBanner: {
    backgroundColor: '#FEE2E2',
    color: COLORS.danger,
    borderRadius: 8,
    padding: SPACING.sm,
    fontSize: 14,
  },
  input: {
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    paddingVertical: SPACING.sm + 4,
    paddingHorizontal: SPACING.md,
    fontSize: 16,
    color: COLORS.textPrimary,
  },
  button: {
    backgroundColor: COLORS.free,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
  },
  buttonDisabled: { opacity: 0.6 },
  buttonText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  switchLink: { alignItems: 'center', paddingVertical: SPACING.sm },
  switchText: { color: COLORS.free, fontSize: 14 },
});
