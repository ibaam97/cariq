// Standard header back button. Used as `headerLeft` on stack screens so every
// back affordance in the app looks identical — matches the onboarding convention
// (← Back, free-tier teal). Pops to whatever pushed the current screen.
import { Pressable, StyleSheet, Text } from 'react-native';
import { useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';

export default function HeaderBack() {
  const router = useRouter();
  const handlePress = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace('/(tabs)/maintenance');
    }
  };

  return (
    <Pressable
      onPress={handlePress}
      accessibilityRole="button"
      accessibilityLabel="Go back"
      hitSlop={SPACING.md}
      style={styles.btn}
    >
      <Text style={styles.text}>← Back</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  btn: { paddingRight: SPACING.md },
  text: { color: COLORS.free, fontSize: 15 },
});
