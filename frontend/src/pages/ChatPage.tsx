import { useCallback, useEffect, useRef, useState } from 'react';
import Composer from '../components/Composer';
import ConversationList from '../components/ConversationList';
import ConversationNotice from '../components/ConversationNotice';
import ConversationPanel from '../components/ConversationPanel';
import DeleteConfirm from '../components/DeleteConfirm';
import { errorMessage, limitMessage } from '../components/errorMessage';
import EmptyState from '../components/EmptyState';
import LimitStatus from '../components/LimitStatus';
import ListFailureStatus from '../components/ListFailureStatus';
import Modal from '../components/Modal';
import TurnView from '../components/TurnView';
import { useChat } from '../hooks/useChat';
import { useConversations } from '../hooks/useConversations';
import { useOffScreen } from '../hooks/useOffScreen';
import { useStickToBottom } from '../hooks/useStickToBottom';
import type { Turn } from '../types/chat';
import type { ConversationSummary } from '../types/conversation';

/** `limitSeconds` não muda durante a contagem, para o aviso ser lido uma vez só. */
function announcement(turn: Turn, limitSeconds: number | null): string {
  if (turn.status === 'done') return 'Resposta pronta.';
  if (turn.status === 'stopped') return 'Resposta interrompida.';
  if (turn.status === 'error') {
    const reason = turn.errorCode === 'RATE_LIMITED' ? limitMessage(limitSeconds) : errorMessage(turn.errorCode);
    return `A resposta falhou. ${reason}`;
  }
  return turn.searching ? `Buscando na wiki: ${turn.searching}` : 'Respondendo.';
}

const VIEW_ANNOUNCEMENT = {
  loading: 'Abrindo a conversa.',
  error: 'Não foi possível abrir a conversa.',
  notFound: 'Conversa não encontrada.',
};

export default function ChatPage() {
  const list = useConversations();
  const chat = useChat(list.refresh);
  const input = useRef<HTMLTextAreaElement>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const [removal, setRemoval] = useState<{ target: ConversationSummary; status: 'idle' | 'pending' | 'failed' } | null>(null);
  // Onde anunciar a exclusão: com a gaveta aberta, o resto da página é inerte para o leitor de tela.
  const [removedNotice, setRemovedNotice] = useState<'page' | 'drawer' | null>(null);
  const [statusAtOpen, setStatusAtOpen] = useState('');
  const sidebar = useRef<HTMLElement>(null);
  const drawer = useRef<HTMLDivElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const deleted = useRef(false);

  const last = chat.turns.at(-1);
  const limited = chat.secondsLeft > 0;
  // null: o servidor não disse quanto falta.
  const secondsLeft = chat.limit ? chat.secondsLeft : null;
  const started = chat.view !== 'ready' || chat.turns.length > 0;
  // Fontes e `done` ficam de fora: a tela não pula para o fim da lista de fontes.
  const { ref: scroller, onScroll, follow } = useStickToBottom(
    chat.conversationId,
    last ? `${chat.turns.length}|${last.answer.length}|${last.searching}|${last.status === 'error'}` : null,
  );

  const { ref: limitedTurnRef, offScreen } = useOffScreen(scroller);
  const turnShowsLimit = last?.errorCode === 'RATE_LIMITED';

  // Em toque, focar o campo abriria o teclado por cima da resposta.
  const focusInput = useCallback(() => {
    if (window.matchMedia?.('(pointer: coarse)').matches) return;
    input.current?.focus();
  }, []);

  // A janela alargou e a lista lateral apareceu: o painel do celular não faz mais sentido.
  useEffect(() => {
    const wide = window.matchMedia?.('(min-width: 48rem)');
    const close = () => wide?.matches && setPanelOpen(false);
    wide?.addEventListener?.('change', close);
    return () => wide?.removeEventListener?.('change', close);
  }, []);

  // O botão "Apagar" sumiu junto com a conversa: o foco vai para um controle visível.
  // Roda depois de o diálogo fechar, porque efeitos do pai vêm depois dos filhos.
  useEffect(() => {
    if (removal || !deleted.current) return;
    deleted.current = false;
    const newIn = (panel: HTMLElement | null) => panel?.querySelector<HTMLButtonElement>('[data-new-conversation]');
    // tela estreita com a gaveta fechada: a lista lateral está escondida
    const wide = window.matchMedia?.('(min-width: 48rem)').matches;
    (panelOpen ? newIn(drawer.current) : wide ? newIn(sidebar.current) : opener.current)?.focus();
    // depois de o diálogo sair: atrás de um modal o leitor de tela não ouve
    setTimeout(() => setRemovedNotice(panelOpen ? 'drawer' : 'page'), 100);
  }, [removal, panelOpen]);

  const ask = (question: string) => {
    follow();
    const sent = chat.ask(question);
    if (sent) focusInput();
    return sent;
  };

  const startNew = () => {
    setPanelOpen(false);
    chat.reset();
    focusInput();
  };

  async function confirmDelete() {
    if (!removal || removal.status === 'pending') return;
    const { target } = removal;
    setRemoval({ target, status: 'pending' });
    // Antes do DELETE: uma resposta que terminasse depois salvaria a conversa de novo.
    if (chat.isOpen(target.id)) chat.stop();
    try {
      await list.remove(target.id);
    } catch {
      void list.refresh(); // o servidor pode ter apagado mesmo assim
      setRemoval({ target, status: 'failed' });
      return;
    }
    deleted.current = true;
    // Só limpa a tela se a apagada ainda for a aberta (voltar/avançar pode ter trocado).
    if (chat.isOpen(target.id)) {
      chat.reset('replace');
      setPanelOpen(false);
    }
    setRemoval(null);
  }

  const conversations = (
    <ConversationList
      items={list.items}
      loading={list.loading}
      failed={list.failed}
      currentId={chat.conversationId}
      onSelect={(id) => {
        setPanelOpen(false);
        chat.open(id);
      }}
      onDelete={(target) => {
        setRemovedNotice(null); // esvazia para a próxima exclusão ser anunciada também
        setRemoval({ target, status: 'idle' });
      }}
      onRetry={() => void list.refresh()}
    />
  );

  const status =
    chat.view !== 'ready'
      ? VIEW_ANNOUNCEMENT[chat.view]
      : !last
        ? ''
        : chat.live
          ? announcement(last, limited ? chat.limit!.seconds : secondsLeft)
          : 'Conversa aberta.';

  return (
    <div className="flex h-dvh font-serif text-pale">
      <aside ref={sidebar} className="hidden w-72 shrink-0 border-r border-mist/20 md:block">
        <ConversationPanel onNew={startNew}>{conversations}</ConversationPanel>
      </aside>

      <div className="cavern flex min-w-0 flex-1 flex-col">
        <header className={`border-b border-mist/20 ${started ? '' : 'md:hidden'}`}>
          <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-5 py-2.5">
            <button
              ref={opener}
              type="button"
              onClick={() => {
                setRemovedNotice(null);
                setStatusAtOpen(status);
                setPanelOpen(true);
              }}
              aria-haspopup="dialog"
              className="shrink-0 rounded-full border border-mist/50 px-3 py-1.5 text-sm hover:border-lumen hover:text-lumen md:hidden"
            >
              Conversas
            </button>
            {started && (
              <h1 className="min-w-0 text-center text-[0.95rem] leading-tight sm:text-lg sm:tracking-wide md:py-1 md:text-left">
                Hollow Knight Lore Explore
              </h1>
            )}
            <button
              type="button"
              onClick={startNew}
              aria-label="Nova conversa"
              className="ml-auto shrink-0 rounded-full border border-mist/50 px-3 py-1.5 text-sm hover:border-lumen hover:text-lumen md:hidden"
            >
              Nova<span className="hidden sm:inline"> conversa</span>
            </button>
          </div>
        </header>

        <main ref={scroller} onScroll={onScroll} className="relative min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto flex min-h-full max-w-2xl flex-col px-5">
            {chat.view !== 'ready' ? (
              <ConversationNotice
                view={chat.view}
                // em erro, abrir a mesma conversa busca de novo
                onRetry={() => chat.open(chat.conversationId)}
                onNew={startNew}
              />
            ) : chat.turns.length === 0 ? (
              <EmptyState onAsk={ask} disabled={limited} />
            ) : (
              <ol className="space-y-12 py-8" aria-label="Conversa">
                {chat.turns.map((turn) => (
                  <TurnView
                    key={turn.id}
                    turn={turn}
                    secondsLeft={secondsLeft}
                    errorRef={turn === last && turnShowsLimit ? limitedTurnRef : undefined}
                    onRetry={
                      // repetir um CONFLICT daria o mesmo erro
                      turn === last && turn.errorCode !== 'CONFLICT'
                        ? () => {
                            follow();
                            chat.retry(turn.id);
                            focusInput();
                          }
                        : undefined
                    }
                  />
                ))}
              </ol>
            )}
          </div>
        </main>

        <Composer
          inputRef={input}
          responding={chat.responding}
          blocked={chat.view !== 'ready'}
          limited={limited}
          notice={limited && (!turnShowsLimit || offScreen) ? limitMessage(chat.secondsLeft) : null}
          onSend={ask}
          onStopFocusLost={focusInput}
          onStop={() => {
            chat.stop();
            focusInput();
          }}
        />
      </div>

      <Modal
        open={panelOpen}
        label="Conversas salvas"
        onClose={() => setPanelOpen(false)}
        className="m-0 h-dvh max-h-none w-[min(20rem,85vw)] border-r border-mist/30"
      >
        <div ref={drawer} className="h-full">
          <ConversationPanel onNew={startNew} onClose={() => setPanelOpen(false)}>
            {conversations}
          </ConversationPanel>
          <p role="status" className="sr-only">
            {removedNotice === 'drawer' ? 'Conversa apagada.' : ''}
          </p>
          <ListFailureStatus failed={list.failed} />
        </div>
      </Modal>

      <Modal
        open={removal !== null}
        label="Apagar conversa"
        locked={removal?.status === 'pending'}
        onClose={() => setRemoval(null)}
        className="m-auto w-[min(24rem,calc(100vw-2rem))] rounded-3xl border border-mist/40"
      >
        {removal && (
          <DeleteConfirm
            title={removal.target.title}
            status={removal.status}
            onCancel={() => setRemoval(null)}
            onConfirm={() => void confirmDelete()}
          />
        )}
      </Modal>

      {/* atrás da gaveta o anúncio se perderia: espera ela fechar, e só muda se o status for outro */}
      <p role="status" className="sr-only">
        {panelOpen ? statusAtOpen : status}
      </p>
      <p role="status" className="sr-only">
        {removedNotice === 'page' ? 'Conversa apagada.' : ''}
      </p>
      <ListFailureStatus failed={list.failed} />
      <LimitStatus limited={limited} announcedByTurn={turnShowsLimit} />
    </div>
  );
}
