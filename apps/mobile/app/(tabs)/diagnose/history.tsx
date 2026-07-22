// Full diagnosis history, nested under the diagnose tab so the bottom nav stays
// and the stack provides a back button. Lists all past diagnoses via GET /diagnoses.
import HistoryList from '@/features/diagnosis/HistoryList';

export default function DiagnoseHistoryScreen() {
  return <HistoryList />;
}
