<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  let { on, label, onchange }: { on: boolean; label: string; onchange: (on: boolean) => void } =
    $props();
</script>

<button role="switch" aria-checked={on} aria-label={label} onclick={() => onchange(!on)}>
  <span></span>
</button>

<style>
  button {
    flex: none;
    justify-content: flex-start;
    width: 40px;
    min-height: 22px;
    padding: 3px;
    border-radius: 11px;
    background: var(--ink-deep);
  }
  button:hover:not(:disabled) {
    background: var(--ink-deep);
  }
  span {
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: var(--dim);
    transition:
      translate 0.15s var(--ease),
      background-color 0.15s;
  }
  [aria-checked='true'],
  [aria-checked='true']:hover:not(:disabled) {
    background: var(--on-fill);
  }
  [aria-checked='true'] span {
    translate: 18px 0;
    background: var(--accent);
  }
</style>
