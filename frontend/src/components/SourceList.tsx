import type { License, Source } from '../types/chat';
import SourceItem from './SourceItem';

type SourceListProps = {
  turnId: string;
  sources: Source[];
  license: License;
};

export default function SourceList({ turnId, sources, license }: SourceListProps) {
  return (
    <section className="mt-7 rounded-t-3xl rounded-b-md bg-stone/70 px-5 pt-4 pb-4">
      <h3 className="text-mist">Fontes</h3>
      <ul className="divide-y divide-mist/20">
        {sources.map((source) => (
          <SourceItem key={source.number} detailsId={`source-${turnId}-${source.number}`} source={source} />
        ))}
      </ul>
      <p className="border-t border-mist/20 pt-3 text-sm text-mist">
        Trechos da wiki sob a licença{' '}
        <a href={license.url} target="_blank" rel="noreferrer" className="underline underline-offset-4 hover:text-pale">
          {license.name}
        </a>
      </p>
    </section>
  );
}
