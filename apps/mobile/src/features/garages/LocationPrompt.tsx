import { useRef, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import * as Location from 'expo-location';

import { COLORS, LOCATION_REQUEST_TIMEOUT_MS, SPACING } from '@/lib/constants';

type LocationFallbackReason =
  | 'permission_denied'
  | 'location_unavailable'
  | 'location_timeout'
  | 'user_selected_text';

type Props = {
  busy?: boolean;
  onLocationStart: () => void;
  onGpsLocation: (lat: number, lng: number) => void;
  onTextLocation: (query: string) => void;
  onLocationFallback: (reason: LocationFallbackReason) => void;
};

class LocationTimeoutError extends Error {
  constructor() {
    super('Location request timed out');
    this.name = 'LocationTimeoutError';
  }
}

function getCurrentPositionWithTimeout(): Promise<Location.LocationObject> {
  return new Promise((resolve, reject) => {
    const timeoutId = setTimeout(
      () => reject(new LocationTimeoutError()),
      LOCATION_REQUEST_TIMEOUT_MS,
    );

    void Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }).then(
      (position) => {
        clearTimeout(timeoutId);
        resolve(position);
      },
      (error: unknown) => {
        clearTimeout(timeoutId);
        reject(error);
      },
    );
  });
}

export default function LocationPrompt({
  busy = false,
  onLocationStart,
  onGpsLocation,
  onTextLocation,
  onLocationFallback,
}: Props) {
  const [query, setQuery] = useState('');
  const [locating, setLocating] = useState(false);
  const [showRationale, setShowRationale] = useState(false);
  const inputRef = useRef<TextInput>(null);
  const unavailable = busy || locating;

  const enterTextFallback = (reason: LocationFallbackReason) => {
    onLocationFallback(reason);
    inputRef.current?.focus();
  };

  const findUsingCurrentLocation = async () => {
    onLocationStart();
    setLocating(true);
    let permission: Location.LocationPermissionResponse;
    try {
      permission = await Location.getForegroundPermissionsAsync();
    } catch {
      setLocating(false);
      enterTextFallback('location_unavailable');
      return;
    }
    setLocating(false);

    if (permission.granted) {
      let position: Location.LocationObject;
      setLocating(true);
      try {
        position = await getCurrentPositionWithTimeout();
      } catch (error) {
        setLocating(false);
        enterTextFallback(
          error instanceof LocationTimeoutError ? 'location_timeout' : 'location_unavailable',
        );
        return;
      }
      setLocating(false);
      onGpsLocation(position.coords.latitude, position.coords.longitude);
    } else if (permission.status === Location.PermissionStatus.UNDETERMINED) {
      setShowRationale(true);
    } else {
      enterTextFallback('permission_denied');
    }
  };

  const continueWithLocationPermission = async () => {
    setShowRationale(false);
    setLocating(true);
    let permission: Location.LocationPermissionResponse;
    try {
      permission = await Location.requestForegroundPermissionsAsync();
    } catch {
      setLocating(false);
      enterTextFallback('location_unavailable');
      return;
    }
    setLocating(false);

    if (!permission.granted) {
      enterTextFallback('permission_denied');
      return;
    }

    let position: Location.LocationObject;
    setLocating(true);
    try {
      position = await getCurrentPositionWithTimeout();
    } catch (error) {
      setLocating(false);
      enterTextFallback(
        error instanceof LocationTimeoutError ? 'location_timeout' : 'location_unavailable',
      );
      return;
    }
    setLocating(false);
    onGpsLocation(position.coords.latitude, position.coords.longitude);
  };

  const submitTextLocation = () => {
    const normalizedQuery = query.trim();
    if (normalizedQuery && !busy) onTextLocation(normalizedQuery);
  };

  return (
    <View style={styles.container}>
      <Text style={styles.heading}>Find a garage</Text>
      <Text style={styles.subtitle}>Search nearby using your location or enter an area.</Text>

      <Pressable
        accessibilityRole="button"
        disabled={unavailable}
        onPress={() => void findUsingCurrentLocation()}
        style={({ pressed }) => [
          styles.locationButton,
          unavailable && styles.disabledButton,
          pressed && styles.pressed,
        ]}
      >
        {locating ? (
          <ActivityIndicator color="#FFFFFF" />
        ) : (
          <Text style={styles.locationButtonText}>Find garages near me</Text>
        )}
      </Pressable>

      <Text style={styles.alternative}>Or enter a town or area instead</Text>
      <TextInput
        ref={inputRef}
        accessibilityLabel="Town or area"
        value={query}
        onChangeText={setQuery}
        onSubmitEditing={submitTextLocation}
        placeholder="e.g. Rathmines, Dublin"
        placeholderTextColor={COLORS.infra}
        returnKeyType="search"
        autoCorrect={false}
        editable={!unavailable}
        style={styles.input}
      />
      <Pressable
        accessibilityRole="button"
        disabled={!query.trim() || unavailable}
        onPress={submitTextLocation}
        style={({ pressed }) => [
          styles.textButton,
          (!query.trim() || unavailable) && styles.disabledButton,
          pressed && styles.pressed,
        ]}
      >
        <Text style={styles.textButtonText}>Search this area</Text>
      </Pressable>

      <Modal
        animationType="fade"
        transparent
        visible={showRationale}
        onRequestClose={() => setShowRationale(false)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.rationaleCard}>
            <Text style={styles.rationaleTitle}>Use your location?</Text>
            <Text style={styles.rationaleCopy}>
              CarIQ uses your location once to find nearby garages. Your precise location is not
              saved.
            </Text>
            <Pressable
              accessibilityRole="button"
              onPress={() => void continueWithLocationPermission()}
              style={styles.locationButton}
            >
              <Text style={styles.locationButtonText}>Continue</Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              onPress={() => {
                setShowRationale(false);
                enterTextFallback('user_selected_text');
              }}
              style={styles.cancelButton}
            >
              <Text style={styles.cancelButtonText}>Enter a town or area instead</Text>
            </Pressable>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: SPACING.sm,
  },
  heading: {
    color: COLORS.textPrimary,
    fontSize: 22,
    fontWeight: '700',
  },
  subtitle: {
    color: COLORS.textSecondary,
    fontSize: 14,
  },
  locationButton: {
    alignItems: 'center',
    backgroundColor: COLORS.free,
    borderRadius: 10,
    justifyContent: 'center',
    minHeight: 48,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
  },
  locationButtonText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '700',
  },
  alternative: {
    color: COLORS.textSecondary,
    fontSize: 14,
    marginTop: SPACING.xs,
  },
  input: {
    backgroundColor: COLORS.bgPrimary,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    borderWidth: 1,
    color: COLORS.textPrimary,
    fontSize: 16,
    minHeight: 48,
    paddingHorizontal: SPACING.md,
  },
  textButton: {
    alignItems: 'center',
    borderColor: COLORS.free,
    borderRadius: 10,
    borderWidth: 1,
    justifyContent: 'center',
    minHeight: 48,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
  },
  textButtonText: {
    color: COLORS.free,
    fontSize: 16,
    fontWeight: '700',
  },
  disabledButton: {
    opacity: 0.5,
  },
  pressed: {
    opacity: 0.8,
  },
  modalBackdrop: {
    alignItems: 'center',
    backgroundColor: '#00000066',
    flex: 1,
    justifyContent: 'center',
    padding: SPACING.lg,
  },
  rationaleCard: {
    backgroundColor: COLORS.bgPrimary,
    borderRadius: 14,
    gap: SPACING.md,
    padding: SPACING.lg,
    width: '100%',
  },
  rationaleTitle: {
    color: COLORS.textPrimary,
    fontSize: 20,
    fontWeight: '700',
  },
  rationaleCopy: {
    color: COLORS.textSecondary,
    fontSize: 15,
    lineHeight: 22,
  },
  cancelButton: {
    alignItems: 'center',
    paddingVertical: SPACING.sm,
  },
  cancelButtonText: {
    color: COLORS.free,
    fontSize: 15,
    fontWeight: '600',
  },
});
