// Maintenance tab — placeholder screen. Implement reminders/service history in a feature branch.
import { StyleSheet, Text, View } from 'react-native';

export default function MaintenanceScreen() {
  return (
    <View style={styles.container}>
      <Text style={styles.label}>Maintenance</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  label: { fontSize: 24, fontWeight: '600' },
});
