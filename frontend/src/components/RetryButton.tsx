type RetryButtonProps = { onClick: () => void; disabled?: boolean; className?: string };

/** "Tentar de novo" depois de uma falha: laranja, a cor da Infecção. */
export default function RetryButton({ onClick, disabled, className = '' }: RetryButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`rounded-full border border-infection px-4 py-1.5 enabled:hover:bg-infection enabled:hover:text-abyss disabled:border-mist/40 disabled:text-mist ${className}`}
    >
      Tentar de novo
    </button>
  );
}
