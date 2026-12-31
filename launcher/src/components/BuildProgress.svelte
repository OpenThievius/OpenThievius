<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- What the build under the main button is doing. Adapted from OpenRAC's launcher/src/components/JobProgress.svelte at
     79f28d33cb275df8342a91a02ae62d5740355675 (THIRD_PARTY_NOTICES.md). -->
<script lang="ts">
  import type { Build } from '../lib/launcher.svelte';
  import Icon from './Icon.svelte';

  let { build }: { build: Build } = $props();

  let open = $state(false);
  let box = $state<HTMLPreElement | null>(null);

  const text = $derived(build.lines.join('\n'));

  // The newest line is in view while the box is open.
  $effect(() => {
    if (box && text) box.scrollTop = box.scrollHeight;
  });
</script>

<div class="job">
  <div class="top">
    <span class="step" role="status">{build.step}…</span>
    {#if build.percent !== null}<span class="percent">{build.percent} %</span>{/if}
    <button aria-expanded={open} aria-controls="build-details" onclick={() => (open = !open)}>
      Details<span class={['caret', { open }]}><Icon name="down" size={14} /></span>
    </button>
  </div>
  <div
    class="track"
    role="progressbar"
    aria-label={build.step}
    aria-valuemin={0}
    aria-valuemax={100}
    aria-valuenow={build.percent ?? undefined}
  >
    {#if build.percent !== null}<i style:width={`${build.percent}%`}></i>{:else}<i class="moving"
      ></i>{/if}
  </div>
  <p>The first time takes a few minutes. Later builds are quicker.</p>
  {#if open}<pre id="build-details" bind:this={box}>{text ||
        'Nothing has been printed yet.'}</pre>{/if}
</div>

<style>
  .job {
    position: relative;
    display: grid;
    flex: 1 0 100%;
    gap: 8px;
    min-width: 0;
    padding: 12px 16px;
    border-radius: var(--radius);
    background: color-mix(in srgb, var(--ink-deep) 78%, transparent);
  }
  .top {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .step {
    flex: 1;
    overflow: hidden;
    font-size: 0.875rem;
    font-weight: 600;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .percent {
    font-size: 0.8125rem;
    font-variant-numeric: tabular-nums;
  }
  button {
    min-height: 32px;
    padding: 4px 10px;
    background: none;
    color: var(--soft);
    font-size: 0.8125rem;
  }
  .caret {
    display: inline-flex;
    transition: rotate 0.15s;
  }
  .caret.open {
    rotate: 180deg;
  }
  .track {
    position: relative;
    height: 6px;
    overflow: hidden;
    border-radius: 3px;
    background: var(--ink-deep);
  }
  .track i {
    position: absolute;
    inset: 0 auto 0 0;
    border-radius: 3px;
    background: var(--accent);
    transition: width 0.5s ease-out;
  }
  .track .moving {
    width: 35%;
    animation: pass 1.5s ease-in-out infinite;
  }
  @keyframes pass {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(290%);
    }
  }
  p {
    color: var(--soft);
    font-size: 0.8125rem;
  }
  pre {
    max-height: 190px;
    margin: 0;
    padding: 8px 12px;
    overflow: auto;
    border-radius: var(--radius-small);
    background: var(--ink-deep);
    color: var(--soft);
    font: 0.75rem/1.45 var(--mono);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    user-select: text;
  }
</style>
