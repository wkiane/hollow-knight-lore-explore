type RetryButtonProps = { onClick: () => void; className?: string };

/** "Tentar de novo" depois de uma falha: laranja, a cor da Infecção. */
export default function RetryButton({ onClick, className = '' }: RetryButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-full border border-infection px-4 py-1.5 hover:bg-infection hover:text-abyss ${className}`}
    >
      Tentar de novo
    </button>
  );
}
