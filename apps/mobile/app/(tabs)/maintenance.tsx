import { useCallback } from 'react';
import { useNavigation } from 'expo-router';

import MaintenanceTab from '@/features/maintenance/MaintenanceTab';

export default function MaintenanceScreen() {
  const navigation = useNavigation();

  const onUnreadCountChange = useCallback(
    (count: number) => {
      navigation
        .getParent()
        ?.setOptions({ tabBarBadge: count > 0 ? count : undefined });
    },
    [navigation],
  );

  return <MaintenanceTab onUnreadCountChange={onUnreadCountChange} />;
}
