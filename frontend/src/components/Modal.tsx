import { useEffect, useRef, type ReactNode } from 'react';

type ModalProps = {
  open: boolean;
  label: string;
  /** Enquanto true, não dá para dispensar. */
  locked?: boolean;
  /** Esc ou toque fora. */
  onClose: () => void;
  className: string;
  children: ReactNode;
};

/** <dialog> nativo: prende o foco, fecha com Esc e devolve o foco a quem abriu. */
export default function Modal({ open, label, locked = false, onClose, className, children }: ModalProps) {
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
      onCancel={(event) => locked && event.preventDefault()}
      onKeyDown={(event) => locked && event.key === 'Escape' && event.preventDefault()}
      // O Chrome pode fechar no segundo Esc apesar do preventDefault: reabre.
      onClose={() => (locked && open ? ref.current!.showModal() : onClose())}
      // o conteúdo cobre o diálogo inteiro: clique no próprio <dialog> é no fundo
      onClick={(event) => !locked && event.target === event.currentTarget && onClose()}
      className={`bg-abyss font-serif text-pale backdrop:bg-black/60 ${className}`}
    >
      {open && children}
    </dialog>
  );
}
