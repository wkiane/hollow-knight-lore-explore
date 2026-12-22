import { useCallback, useEffect, useRef, useState } from 'react';
import Composer from '../components/Composer';
import ConversationList from '../components/ConversationList';
import ConversationNotice from '../components/ConversationNotice';
import ConversationPanel from '../components/ConversationPanel';
import DeleteConfirm from '../components/DeleteConfirm';
import { errorMessage } from '../components/errorMessage';
import EmptyState from '../components/EmptyState';
import Modal from '../components/Modal';
import TurnView from '../components/TurnView';
import { useChat } from '../hooks/useChat';
import { useConversations } from '../hooks/useConversations';
import { useStickToBottom } from '../hooks/useStickToBottom';
import type { Turn } from '../types/chat';
import type { ConversationSummary } from '../types/conversation';

function announcement(turn: Turn): string {
  if (turn.status === 'done') return 'Resposta pronta.';
  if (turn.status === 'stopped') return 'Resposta interrompida.';
  if (turn.status === 'error') return `A resposta falhou. ${errorMessage(turn.errorCode)}`;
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
  const [deleting, setDeleting] = useState<ConversationSummary | null>(null);
  const sidebar = useRef<HTMLElement>(null);
  const drawer = useRef<HTMLDivElement>(null);
  const deleted = useRef(false);
  // Quem está aberta quando o DELETE responde, e não quando foi pedido.
  const openId = useRef(chat.conversationId);
  useEffect(() => {
    openId.current = chat.conversationId;
  }, [chat.conversationId]);

  const last = chat.turns.at(-1);
  const started = chat.view !== 'ready' || chat.turns.length > 0;
  // Fontes e `done` ficam de fora: a tela não pula para o fim da lista de fontes.
  const { ref: scroller, onScroll, follow } = useStickToBottom(
    chat.conversationId,
    last ? `${chat.turns.length}|${last.answer.length}|${last.searching}|${last.status === 'error'}` : null,
  );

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

  // O botão "Apagar" sumiu junto com a conversa: o foco vai para um lugar que existe.
  // Roda depois de o diálogo fechar, porque efeitos do pai vêm depois dos filhos.
  useEffect(() => {
    if (deleting || !deleted.current) return;
    deleted.current = false;
    const panel = panelOpen ? drawer.current : sidebar.current;
    panel?.querySelector<HTMLButtonElement>('[data-new-conversation]')?.focus();
  }, [deleting, panelOpen]);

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

  async function confirmDelete(target: ConversationSummary) {
    // Antes do DELETE: uma resposta que terminasse depois salvaria a conversa de novo.
    if (target.id === openId.current) chat.stop();
    await list.remove(target.id);
    deleted.current = true;
    if (target.id === openId.current) {
      chat.reset('replace');
      setPanelOpen(false);
    }
    setDeleting((current) => (current?.id === target.id ? null : current));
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
      onDelete={setDeleting}
      onRetry={() => void list.refresh()}
    />
  );

  return (
    <div className="flex h-dvh font-serif text-pale">
      <aside ref={sidebar} className="hidden w-72 shrink-0 border-r border-mist/20 md:block">
        <ConversationPanel onNew={startNew}>{conversations}</ConversationPanel>
      </aside>

      <div className="cavern flex min-w-0 flex-1 flex-col">
        <header className={`border-b border-mist/20 ${started ? '' : 'md:hidden'}`}>
          <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-5 py-2.5">
            <button
              type="button"
              onClick={() => setPanelOpen(true)}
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
              <EmptyState onAsk={ask} />
            ) : (
              <ol className="space-y-12 py-8" aria-label="Conversa">
                {chat.turns.map((turn) => (
                  <TurnView
                    key={turn.id}
                    turn={turn}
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
        </div>
      </Modal>

      <Modal
        open={deleting !== null}
        label="Apagar conversa"
        onClose={() => setDeleting(null)}
        className="m-auto w-[min(24rem,calc(100vw-2rem))] rounded-3xl border border-mist/40"
      >
        {deleting && (
          <DeleteConfirm
            key={deleting.id}
            title={deleting.title}
            onCancel={() => setDeleting(null)}
            onConfirm={() => confirmDelete(deleting)}
          />
        )}
      </Modal>

      <p role="status" className="sr-only">
        {chat.view !== 'ready' ? VIEW_ANNOUNCEMENT[chat.view] : last ? (chat.live ? announcement(last) : 'Conversa aberta.') : ''}
      </p>
    </div>
  );
}
