// Mods tab — placeholder screen. Implement modifications/upgrades browser in a feature branch.
import { StyleSheet, Text, View } from 'react-native';

export default function ModsScreen() {
  return (
    <View style={styles.container}>
      <Text style={styles.label}>Mods</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  label: { fontSize: 24, fontWeight: '600' },
});
