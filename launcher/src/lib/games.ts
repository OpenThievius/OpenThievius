// SPDX-License-Identifier: AGPL-3.0-or-later
import type { GameId } from '../types';

export interface Game {
  id: GameId;
  number: string;
  series: string;
  name: string;
  year: number;
  /** The versions that were released in another year than the first. */
  laterYears?: Record<string, number>;
  /** Official art. A game without it shows its drawn background. */
  art?: { banner: string; disc: string };
}

const gamesById: Record<GameId, Game> = {
  sly1: {
    id: 'sly1',
    number: '1',
    series: 'Sly Cooper',
    name: 'The Thievius Raccoonus',
    year: 2002,
    laterYears: { eu: 2003 },
    art: { banner: '/img/sly1-bg.webp', disc: '/img/discs/sly1-ntsc.webp' }
  },
  sly2: {
    id: 'sly2',
    number: '2',
    series: 'Sly 2',
    name: 'Band of Thieves',
    year: 2004,
    art: { banner: '/img/sly2-bg.webp', disc: '/img/discs/sly2-ntsc.webp' }
  },
  sly3: { id: 'sly3', number: '3', series: 'Sly 3', name: 'Honor Among Thieves', year: 2005 }
};

export const games = Object.values(gamesById);

export function gameById(id: GameId): Game {
  return gamesById[id];
}
