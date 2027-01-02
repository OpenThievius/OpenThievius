<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The copies of a game's saves. What cannot be undone is asked for twice. -->
<script lang="ts">
  import { namedTime, sizeText } from '../lib/format';
  import { launcher } from '../lib/launcher.svelte';
  import type { GameId } from '../types';
  import Icon from './Icon.svelte';

  let { game, busy }: { game: GameId; busy: boolean } = $props();

  const backups = $derived(launcher.snapshot?.backups[game] ?? []);
  const saved = $derived((launcher.snapshot?.saves[game]?.bytes ?? 0) > 0);

  /** The backup whose deletion waits for a second press. */
  let asked = $state('');

  function remove(name: string) {
    if (asked !== name) {
      asked = name;

      return;
    }

    asked = '';
    void launcher.deleteBackup(game, name);
  }
</script>

<h2>Backups</h2>
<div class="setting">
  <div>
    <h3>Back up the saves</h3>
    <p>A copy of the save folder to go back to. Restoring one backs up the saves it replaces.</p>
  </div>
  <button disabled={busy || !saved} onclick={() => void launcher.createBackup(game)}>
    <Icon name="save" size={16} />Back up now
  </button>
</div>
{#each backups as backup (backup.name)}
  <div class="setting">
    <div>
      <h3>{namedTime(backup.name)}</h3>
      <p>{sizeText(backup.bytes)}</p>
    </div>
    <button disabled={busy} onclick={() => void launcher.restoreBackup(game, backup.name)}>
      Restore
    </button>
    <button disabled={busy} onclick={() => remove(backup.name)} onblur={() => (asked = '')}>
      {asked === backup.name ? 'Delete for good?' : 'Delete'}
    </button>
  </div>
{/each}
