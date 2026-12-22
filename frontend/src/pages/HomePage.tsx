import StatusCard from '../components/StatusCard';
import { useHealth } from '../hooks/useHealth';

export default function HomePage() {
  const { result, loading, check } = useHealth();
  return (
    <main className="flex min-h-screen items-center justify-center bg-paper p-4 font-sans text-ink">
      <StatusCard result={result} loading={loading} onRetry={() => void check()} />
    </main>
  );
}
