<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- The launcher, or one game, as an entry of the player's Steam library. Nothing without Steam. Adapted from OpenRAC's
     launcher/src/components/AddToSteam.svelte at 294bb624a647d0d5395a0b1554922fa75c3a502d (THIRD_PARTY_NOTICES.md). -->
<script lang="ts">
  import { invoke } from '@tauri-apps/api/core';

  import { launcher } from '../lib/launcher.svelte';
  import type { GameId, SteamState } from '../types';

  let { game }: { game?: GameId } = $props();

  let steam = $state<SteamState>('noSteam');
  let busy = $state(false);

  const what = $derived(game ? 'this game' : 'OpenThievius');
  const lines = $derived<Record<SteamState, string>>({
    noSteam: '',
    flatpakSteam: "Flatpak Steam can't start OpenThievius. Use Steam's normal package to add it.",
    noUser: 'Sign in to Steam once to add to it.',
    notAdded: `Add ${what} to your Steam library${game ? ', to start it without this window' : ''}. An open Steam restarts.`,
    added: 'In your Steam library.',
    outdated: 'In your Steam library, starting a launcher that has since moved.',
    startedBySteam: 'Steam started OpenThievius. Start it outside Steam to add to Steam.'
  });

  $effect(() => {
    const asked = game;

    steam = 'noSteam';
    void invoke<SteamState>('steam_state', { gameId: asked }).then(
      (found) => {
        if (asked === game) steam = found;
      },
      () => undefined
    );
  });

  async function add() {
    const asked = game;

    busy = true;

    try {
      const found = await invoke<SteamState>('steam_add', { gameId: asked });

      if (asked === game) steam = found;
      launcher.say('Added. Steam shows it the next time it opens.', 'success');
    } catch (error) {
      launcher.say(String(error), 'error');
    }

    busy = false;
  }
</script>

{#if steam !== 'noSteam'}
  <div class="setting">
    <div>
      <h3>Steam</h3>
      <p>{lines[steam]}</p>
    </div>
    <button
      disabled={busy || !!launcher.running || (steam !== 'notAdded' && steam !== 'outdated')}
      onclick={() => void add()}
    >
      {steam === 'added' ? 'In Steam' : steam === 'outdated' ? 'Update in Steam' : 'Add to Steam'}
    </button>
  </div>
{/if}
