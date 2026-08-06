// More tab — account info and sign out.
import { Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import { COLORS } from '@/lib/constants';
import { useSession } from '@/lib/session';
import type { CountryCode } from '@/services/auth';

const COUNTRY_OPTIONS: Array<{ code: CountryCode; label: string }> = [
  { code: 'GB', label: 'United Kingdom' },
  { code: 'IE', label: 'Ireland' },
];

export default function MoreScreen() {
  const { user, signOut, updateCountry } = useSession();

  const onSignOut = () => {
    Alert.alert('Sign out?', 'You will need to sign in again.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Sign out',
        style: 'destructive',
        onPress: () => { void signOut(); },
      },
    ]);
  };

  const onCountryPress = (country: CountryCode) => {
    if (!user || user.country === country) return;
    void updateCountry(country).catch((err: unknown) => {
      Alert.alert(
        'Could not update country',
        err instanceof Error ? err.message : 'Please try again.',
      );
    });
  };

  return (
    <View style={styles.container}>
      <View style={styles.section}>
        <Text style={styles.sectionLabel}>Account</Text>
        <Text style={styles.email}>{user?.email}</Text>
        <Text style={styles.tier}>{user?.tier === 'pro' ? 'Pro' : 'Free'}</Text>
        <Text style={styles.countryLabel}>Country</Text>
        <View style={styles.countryOptions}>
          {COUNTRY_OPTIONS.map((option) => {
            const active = user?.country === option.code;
            return (
              <Pressable
                key={option.code}
                style={[styles.countryChip, active && styles.countryChipActive]}
                onPress={() => onCountryPress(option.code)}
                accessibilityRole="button"
                accessibilityLabel={option.label}
              >
                <Text style={[styles.countryText, active && styles.countryTextActive]}>{option.label}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      <Pressable style={styles.signOut} onPress={onSignOut}>
        <Text style={styles.signOutText}>Sign out</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 24, gap: 24 },
  section: { gap: 4 },
  sectionLabel: { fontSize: 12, fontWeight: '600', color: COLORS.infra, textTransform: 'uppercase' },
  email: { fontSize: 18, fontWeight: '600', color: '#111' },
  tier: { fontSize: 14, color: COLORS.infra },
  countryLabel: { marginTop: 12, fontSize: 14, fontWeight: '600', color: '#111' },
  countryOptions: { gap: 8, marginTop: 8 },
  countryChip: {
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    paddingVertical: 10,
    paddingHorizontal: 12,
  },
  countryChipActive: { borderColor: COLORS.free, backgroundColor: '#CCFBF1' },
  countryText: { color: '#111', fontSize: 15 },
  countryTextActive: { color: COLORS.free, fontWeight: '600' },
  signOut: {
    borderWidth: 1,
    borderColor: COLORS.infra,
    borderRadius: 8,
    paddingVertical: 14,
    alignItems: 'center',
  },
  signOutText: { color: COLORS.infra, fontSize: 16, fontWeight: '600' },
});
