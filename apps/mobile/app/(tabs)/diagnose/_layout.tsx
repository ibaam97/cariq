// Diagnose tab stack: the hub (index) and the full history list. Nesting these
// under the tab keeps the bottom tab bar visible and gives history a back button.
import { Stack } from 'expo-router';

export default function DiagnoseStackLayout() {
  return (
    <Stack>
      <Stack.Screen name="index" options={{ title: 'Diagnose' }} />
      <Stack.Screen name="history" options={{ title: 'History' }} />
    </Stack>
  );
}
