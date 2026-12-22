import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import AnswerText from './AnswerText';

const sources = [1, 2].map((number) => ({ number, id: number, page: 'P', section: '', text: 't', url: 'u', revision_id: 1 }));
const show = (text: string) => render(<AnswerText text={text} sources={sources} onCite={() => {}} />).container;
const cited = () => screen.queryAllByRole('button').map((b) => b.textContent);

describe('AnswerText', () => {
  it.each(['Rei [1, 2].', 'Rei [1,2].', 'Rei [1][2].', 'Rei [1, 9, 2].'])('cita cada número com fonte em "%s"', (text) => {
    const container = show(text);
    expect(cited()).toEqual(['1', '2']);
    expect(container.textContent).toBe('Rei 12.');
  });

  it('some com o grupo sem nenhuma fonte', () => {
    expect(show('Rei [8, 9].').textContent).toBe('Rei.');
  });

  it.each(['Rei [', 'Rei [1,', 'Rei [1, ', 'Rei [1, 2'])('esconde o marcador incompleto em "%s"', (text) => {
    expect(show(text).textContent).toBe('Rei');
  });
});
