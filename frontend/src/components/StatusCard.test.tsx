import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import StatusCard from './StatusCard';

describe('StatusCard', () => {
  it('mostra carregando', () => {
    render(<StatusCard result={null} loading onRetry={vi.fn()} />);
    expect(screen.getByRole('heading', { name: 'Verificando…' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Verificar de novo' })).toBeDisabled();
  });

  it('mostra ok com os dois checks', () => {
    render(<StatusCard result={{ state: 'ok', checks: { database: 'ok', redis: 'ok' } }} loading={false} onRetry={vi.fn()} />);
    expect(screen.getByRole('heading', { name: 'API no ar' })).toBeInTheDocument();
    expect(screen.getAllByText('Funcionando')).toHaveLength(2);
  });

  it('mostra degradado com redis fora do ar', () => {
    render(<StatusCard result={{ state: 'degraded', checks: { database: 'ok', redis: 'down' } }} loading={false} onRetry={vi.fn()} />);
    expect(screen.getByRole('heading', { name: 'API degradada' })).toBeInTheDocument();
    expect(screen.getByText('Fora do ar')).toBeInTheDocument();
  });

  it('mostra fora do ar sem lista de checks e permite tentar de novo', async () => {
    const onRetry = vi.fn();
    render(<StatusCard result={{ state: 'unreachable' }} loading={false} onRetry={onRetry} />);
    expect(screen.getByRole('heading', { name: 'API fora do ar' })).toBeInTheDocument();
    expect(screen.queryByRole('list')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Verificar de novo' }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
