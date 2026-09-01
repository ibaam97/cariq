// Root layout: boots the app, determines initial route, listens for auth events.
import { Stack, useRouter } from 'expo-router';
import { useEffect } from 'react';

import { onAuthCleared } from '@/lib/events';
import { SessionProvider } from '@/lib/session';
// app/_layout.tsx
import * as Sentry from "@sentry/react-native";

Sentry.init({
  dsn: process.env.EXPO_PUBLIC_SENTRY_DSN,
  environment: process.env.EXPO_PUBLIC_ENV ?? "development",
  tracesSampleRate: 0.2,
  sendDefaultPii: false,        // same GDPR stance as the API
});


function RootLayout() {
  const router = useRouter();

  useEffect(() => {
    return onAuthCleared(() => {
      router.replace('/(auth)/login');
    });
  }, [router]);

  return (
    <SessionProvider>
      <Stack screenOptions={{ headerShown: false }}>
        <Stack.Screen name="index" />
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="(auth)" />
        <Stack.Screen name="(onboarding)" />
        <Stack.Screen name="car" />
        <Stack.Screen name="cars" />
        <Stack.Screen name="maintenance" />
        <Stack.Screen name="diagnosis" />
      </Stack>
    </SessionProvider>
  );
}

export default Sentry.wrap(RootLayout);  
