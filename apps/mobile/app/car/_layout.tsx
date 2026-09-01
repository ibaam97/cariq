// car/ stack: edit screen for the active car.
import { Stack } from 'expo-router';

export default function CarLayout() {
  return (
    <Stack>
      <Stack.Screen name="edit" options={{ title: 'My Car' }} />
      <Stack.Screen name="mileage" options={{ title: 'Update mileage', presentation: 'modal' }} />
    </Stack>
  );
}
