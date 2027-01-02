// SPDX-License-Identifier: AGPL-3.0-or-later
/** The time a backup or a log is named after (UTC), as the player reads it. */
export function namedTime(name: string): string {
  const [date, time] = name.split('_');

  return new Date(`${date}T${time.replaceAll('-', ':')}Z`).toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short'
  });
}

export function sizeText(bytes: number): string {
  return bytes < 1_000_000
    ? `${Math.max(1, Math.round(bytes / 1000))} kB`
    : `${(bytes / 1_000_000).toFixed(1)} MB`;
}
