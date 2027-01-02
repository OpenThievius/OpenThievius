<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- A drawn disc. Its shape (the mask, the clear ring, the sheen) is adapted from OpenRAC's launcher/src/components/Disc.svelte at
     79f28d33cb275df8342a91a02ae62d5740355675; the label is the retail print where the game has art, else the launcher's own picture. -->
<script lang="ts">
  import type { Game } from '../lib/games';

  let { game }: { game: Game } = $props();
</script>

<span class="disc">
  <span class="face">
    {#if game.art}
      <span class="label print" style={`background-image: url('${game.art.disc}')`}></span>
    {:else}
      <span class="label" style={`background-image: url('/background-${game.id}.svg')`}></span>
      <span class="number">{game.number}</span>
      <span class="ring"></span>
    {/if}
    <span class="sheen"></span>
  </span>
</span>

<style>
  .disc {
    position: relative;
    display: block;
    width: 100%;
    height: 100%;
    border-radius: 50%;
    box-shadow: 0 4px 7px rgb(0 0 0 / 0.5);
  }
  .face,
  .label,
  .sheen {
    position: absolute;
    inset: 0;
    border-radius: 50%;
  }
  .face {
    overflow: hidden;
    mask: radial-gradient(
      circle closest-side,
      transparent 0 12.6%,
      black 13% 99.2%,
      transparent 100%
    );
  }
  .label {
    background-position: 72% 40%;
    background-size: cover;
    box-shadow: inset 0 0 0 2px color-mix(in srgb, var(--soft) 45%, transparent);
  }
  .print {
    background-position: center;
  }
  .number {
    position: absolute;
    right: 0;
    bottom: 7%;
    left: 0;
    color: var(--text);
    font-size: 0.75rem;
    font-weight: 700;
    line-height: 1;
    text-align: center;
  }
  .ring {
    position: absolute;
    inset: 36%;
    border-radius: 50%;
    background: color-mix(in srgb, var(--soft) 45%, transparent);
  }
  .sheen {
    background: conic-gradient(
      from 210deg,
      transparent 0 8%,
      rgb(255 255 255 / 0.22) 12%,
      transparent 18% 58%,
      rgb(255 255 255 / 0.16) 62%,
      transparent 68%
    );
  }
</style>
