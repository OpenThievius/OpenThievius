// SPDX-License-Identifier: GPL-3.0-or-later
// The themes and game colours of Settings, General. The themes are OpenRAC's (launcher/src/lib/palettes.json at
// 294bb624a647d0d5395a0b1554922fa75c3a502d, THIRD_PARTY_NOTICES.md) under the names of this launcher's colours.
import type { GameId, Preferences } from '../types';

type Colours = Record<string, string>;

export interface Theme {
  id: string;
  name: string;
  /** The page, a panel and the text, as Settings shows it. */
  swatch: [string, string, string];
  colours: Colours;
}

function theme(id: string, name: string, colours: string[]): Theme {
  const [ink, deep, panel, panelHigh, text, soft, dim, line, control, controlHigh] = colours;

  return {
    id,
    name,
    swatch: [ink, panelHigh, text],
    colours: {
      '--ink': ink,
      '--ink-deep': deep,
      '--panel': panel,
      '--panel-high': panelHigh,
      '--text': text,
      '--soft': soft,
      '--dim': dim,
      '--line': line,
      '--control': panel,
      '--control-high': panelHigh,
      '--control-panel': control,
      '--control-panel-high': controlHigh
    }
  };
}

export const themes: Theme[] = [
  // app.css's own colours
  {
    id: 'openthievius',
    name: 'OpenThievius',
    swatch: ['#14171d', '#252b36', '#e6e6eb'],
    colours: {}
  },
  theme('oled', 'OLED black', [
    '#000000',
    '#000000',
    '#0b0b0f',
    '#15151c',
    '#f4f6ff',
    '#a9b2cf',
    '#8a93b4',
    'rgb(160 165 200 / 0.22)',
    '#1e1e1e',
    '#2a2a2a'
  ]),
  theme('nord', 'Nord', [
    '#2e3440',
    '#242933',
    '#3b4252',
    '#434c5e',
    '#eceff4',
    '#d0d6e2',
    '#a7b1c6',
    'rgb(216 222 233 / 0.22)',
    '#434c5e',
    '#4c566a'
  ]),
  theme('mocha', 'Catppuccin Mocha', [
    '#181825',
    '#11111b',
    '#1e1e2e',
    '#29293d',
    '#cdd6f4',
    '#a6adc8',
    '#9399b2',
    'rgb(147 153 178 / 0.22)',
    '#29293d',
    '#313244'
  ])
];

// Fill, words on the dark page, lighter words.
const gameAccents: Record<GameId, [string, string, string]> = {
  sly1: ['#c2410c', '#ff9d6b', '#ffd3bd'],
  sly2: ['#15803d', '#6fd695', '#c4f1d3'],
  sly3: ['#7c3aed', '#b79bff', '#ded0ff']
};

const accentNames = ['--accent', '--accent-text', '--accent-light'];

/** Puts the chosen colours on the page. */
export function applyLook(preferences: Preferences, game: GameId) {
  const style = document.documentElement.style;
  const chosen = themes.find((entry) => entry.id === preferences.theme) ?? themes[0];

  for (const name of Object.keys(themes[1].colours)) style.removeProperty(name);
  for (const name of accentNames) style.removeProperty(name);
  for (const [name, value] of Object.entries(chosen.colours)) style.setProperty(name, value);
  if (preferences.game_colors)
    accentNames.forEach((name, index) => style.setProperty(name, gameAccents[game][index]));
}
