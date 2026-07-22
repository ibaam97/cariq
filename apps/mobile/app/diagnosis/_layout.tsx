// diagnosis/ stack: a single diagnosis conversation by id.
// [id] is the root of this nested stack, so the native header won't draw its own
// back arrow — we supply one that pops back to whatever pushed us (the tab hub).
import { Stack, useRouter } from 'expo-router';
import { Pressable, Text } from 'react-native';

import { COLORS, SPACING } from '@/lib/constants';

function HeaderBack() {
  const router = useRouter();
  return (
    <Pressable
      onPress={() => router.back()}
      accessibilityRole="button"
      accessibilityLabel="Go back"
      hitSlop={SPACING.md}
    >
      <Text style={{ color: COLORS.free, fontSize: 17 }}>‹ Back</Text>
    </Pressable>
  );
}

export default function DiagnosisLayout() {
  return (
    <Stack>
      <Stack.Screen
        name="[id]"
        options={{ title: 'Diagnosis', headerLeft: () => <HeaderBack /> }}
      />
    </Stack>
  );
}
