// Simple pub/sub for cross-module events. Avoids React context overhead for
// non-UI signals like auth being cleared mid-session.

type Listener = () => void;

const authClearedListeners = new Set<Listener>();

export function onAuthCleared(fn: Listener): () => void {
  authClearedListeners.add(fn);
  return () => authClearedListeners.delete(fn);
}

export function emitAuthCleared(): void {
  authClearedListeners.forEach((fn) => fn());
}
