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
import { ApiAuthError } from '@/services/auth';
import PasswordInput from '@/components/PasswordInput';

export default function LoginScreen() {
  const router = useRouter();
  const { signIn } = useSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async () => {
    if (submitting) return;
    setError(null);
    setSubmitting(true);
    try {
      await signIn(email.trim(), password);
      router.replace('/(tabs)/diagnose');
    } catch (err) {
      setError(
        err instanceof ApiAuthError
          ? err.message
          : err instanceof Error
            ? err.message
            : 'Login failed. Please try again.',
      );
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
        <Text style={styles.title}>Log in</Text>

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
          placeholder="Password"
          placeholderTextColor={COLORS.textSecondary}
          autoComplete="password"
          value={password}
          onChangeText={setPassword}
          editable={!submitting}
        />

        <Pressable
          style={[styles.button, submitting && styles.buttonDisabled]}
          disabled={submitting}
          onPress={submit}
          accessibilityRole="button"
        >
          <Text style={styles.buttonText}>{submitting ? 'Logging in…' : 'Log in'}</Text>
        </Pressable>

        <Link href="/(auth)/register" asChild>
          <Pressable style={styles.switchLink}>
            <Text style={styles.switchText}>{"Don't have an account? Register"}</Text>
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
