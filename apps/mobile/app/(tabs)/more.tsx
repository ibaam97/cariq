// More tab — account info and sign out.
import { Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import { COLORS } from '@/lib/constants';
import { useSession } from '@/lib/session';

export default function MoreScreen() {
  const { user, signOut } = useSession();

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

  return (
    <View style={styles.container}>
      <View style={styles.section}>
        <Text style={styles.sectionLabel}>Account</Text>
        <Text style={styles.email}>{user?.email}</Text>
        <Text style={styles.tier}>{user?.tier === 'pro' ? 'Pro' : 'Free'}</Text>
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
  signOut: {
    borderWidth: 1,
    borderColor: COLORS.infra,
    borderRadius: 8,
    paddingVertical: 14,
    alignItems: 'center',
  },
  signOutText: { color: COLORS.infra, fontSize: 16, fontWeight: '600' },
});
