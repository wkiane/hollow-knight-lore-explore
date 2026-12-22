import type { Source } from '../types/chat';

type SourceItemProps = { detailsId: string; source: Source };

export default function SourceItem({ detailsId, source }: SourceItemProps) {
  return (
    <li className="flex gap-3 py-3">
      <span className="w-6 shrink-0 text-lumen tabular-nums">{source.number}</span>
      <div className="min-w-0 flex-1 wrap-anywhere">
        <p lang="en" className="leading-snug">
          {source.page}
          {source.section && <span className="block text-sm text-mist">{source.section}</span>}
        </p>
        <a
          href={source.url}
          target="_blank"
          rel="noreferrer"
          aria-label={`Abrir ${source.page} na wiki (nova aba)`}
          className="text-sm text-lumen underline underline-offset-4"
        >
          Abrir na wiki
        </a>
        <details id={detailsId} className="mt-1">
          <summary className="cursor-pointer text-sm text-mist hover:text-pale">Trecho em inglês</summary>
          <blockquote lang="en" className="mt-2 border-l border-mist/40 pl-3 leading-relaxed whitespace-pre-line">
            {source.text}
          </blockquote>
        </details>
      </div>
    </li>
  );
}
