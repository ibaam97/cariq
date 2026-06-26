// Onboarding stack: three steps, no skip.
import { Stack } from 'expo-router';

export default function OnboardingLayout() {
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Screen name="basics" />
      <Stack.Screen name="service-info" />
      <Stack.Screen name="review" />
    </Stack>
  );
}
