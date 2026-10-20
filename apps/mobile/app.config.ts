import type { ConfigContext, ExpoConfig } from 'expo/config';

const mapsPluginOptions = {
  ...(process.env.EXPO_PUBLIC_GOOGLE_MAPS_IOS_API_KEY
    ? { iosGoogleMapsApiKey: process.env.EXPO_PUBLIC_GOOGLE_MAPS_IOS_API_KEY }
    : {}),
  ...(process.env.EXPO_PUBLIC_GOOGLE_MAPS_ANDROID_API_KEY
    ? { androidGoogleMapsApiKey: process.env.EXPO_PUBLIC_GOOGLE_MAPS_ANDROID_API_KEY }
    : {}),
};

export default ({ config }: ConfigContext): Partial<ExpoConfig> => ({
  ...config,
  plugins: [
    ...(config.plugins ?? []),
    ['react-native-maps', mapsPluginOptions],
    './plugins/withIosDeploymentTarget',
  ],
});
