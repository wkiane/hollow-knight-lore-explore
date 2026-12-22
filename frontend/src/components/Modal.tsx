import { useEffect, useRef, type ReactNode } from 'react';

type ModalProps = {
  open: boolean;
  label: string;
  /** Esc ou toque fora. */
  onClose: () => void;
  className: string;
  children: ReactNode;
};

/** <dialog> nativo: prende o foco, fecha com Esc e devolve o foco a quem abriu. */
export default function Modal({ open, label, onClose, className, children }: ModalProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current!;
    if (open && !dialog.open) dialog.showModal();
    else if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-label={label}
      onClose={onClose}
      // o conteúdo cobre o diálogo inteiro: clique no próprio <dialog> é no fundo
      onClick={(event) => event.target === event.currentTarget && onClose()}
      className={`bg-abyss font-serif text-pale backdrop:bg-black/60 ${className}`}
    >
      {open && children}
    </dialog>
  );
}
