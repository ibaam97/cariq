import { useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useRouter } from 'expo-router';
import { COLORS } from '@/lib/constants';
import { useSession } from '@/lib/session';
import type { CountryCode } from '@/services/auth';

type Mode = 'sign-in' | 'sign-up';

const COUNTRY_OPTIONS: Array<{ code: CountryCode; label: string }> = [
  { code: 'GB', label: 'United Kingdom' },
  { code: 'IE', label: 'Ireland' },
];

export default function SignInScreen() {
  const router = useRouter();
  const { signIn, signUp } = useSession();
  const [mode, setMode] = useState<Mode>('sign-in');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [country, setCountry] = useState<CountryCode | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async () => {
    setSubmitting(true);
    try {
      if (mode === 'sign-in') {
        await signIn(email.trim(), password);
      } else {
        if (country === null) {
          throw new Error('Please select your country.');
        }
        await signUp(email.trim(), password, country);
      }
      router.replace('/(tabs)/diagnose');
    } catch (err) {
      Alert.alert(mode === 'sign-in' ? 'Sign in failed' : 'Sign up failed', (err as Error).message);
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
        <Text style={styles.title}>{mode === 'sign-in' ? 'Sign in' : 'Create account'}</Text>

        <TextInput
          style={styles.input}
          placeholder='Email'
          autoCapitalize='none'
          autoComplete='email'
          keyboardType='email-address'
          value={email}
          onChangeText={setEmail}
        />
        <TextInput
          style={styles.input}
          placeholder='Password'
          secureTextEntry
          autoComplete='password'
          value={password}
          onChangeText={setPassword}
        />
        {mode === 'sign-up' ? (
          <View style={styles.countryWrap}>
            {COUNTRY_OPTIONS.map((option) => {
              const active = country === option.code;
              return (
                <Pressable
                  key={option.code}
                  onPress={() => setCountry(option.code)}
                  style={[styles.countryChip, active && styles.countryChipActive]}
                >
                  <Text style={[styles.countryText, active && styles.countryTextActive]}>{option.label}</Text>
                </Pressable>
              );
            })}
          </View>
        ) : null}

        <Pressable
          style={[styles.button, submitting && styles.buttonDisabled]}
          disabled={submitting}
          onPress={submit}
        >
          <Text style={styles.buttonText}>
            {submitting ? '…' : mode === 'sign-in' ? 'Sign in' : 'Sign up'}
          </Text>
        </Pressable>

        <Pressable onPress={() => setMode(mode === 'sign-in' ? 'sign-up' : 'sign-in')}>
          <Text style={styles.toggle}>
            {mode === 'sign-in' ? 'No account? Sign up' : 'Have an account? Sign in'}
          </Text>
        </Pressable>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: 'center', padding: 24, backgroundColor: '#fff' },
  card: { gap: 12 },
  title: { fontSize: 28, fontWeight: '700', marginBottom: 12, color: '#111' },
  input: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 12,
    fontSize: 16,
  },
  countryWrap: { gap: 8 },
  countryChip: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  countryChipActive: { borderColor: COLORS.teal, backgroundColor: '#CCFBF1' },
  countryText: { color: '#111', fontSize: 15 },
  countryTextActive: { color: COLORS.teal, fontWeight: '600' },
  button: {
    backgroundColor: COLORS.teal,
    borderRadius: 8,
    paddingVertical: 14,
    alignItems: 'center',
    marginTop: 8,
  },
  buttonDisabled: { opacity: 0.6 },
  buttonText: { color: '#fff', fontWeight: '600', fontSize: 16 },
  toggle: { marginTop: 12, textAlign: 'center', color: COLORS.gray },
});
