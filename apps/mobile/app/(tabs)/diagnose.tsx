// Diagnose tab — placeholder screen. Implement AI diagnosis flow in a feature branch.
import { StyleSheet, Text, View } from 'react-native';

export default function DiagnoseScreen() {
  return (
    <View style={styles.container}>
      <Text style={styles.label}>Diagnose</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  label: { fontSize: 24, fontWeight: '600' },
});
