<script lang="ts">
  import { onMount } from 'svelte';
  import { get } from 'svelte/store';
  import { goto } from '$app/navigation';
  import { api } from '#lib/api';
  import { momoxUrl, toEan } from '#lib/barcode';
  import { formatDateTime, formatPrice, localeFor } from '#lib/format';
  import { lang, t } from '#lib/i18n';
  import { bookmarklet, parseCapture, type Capture } from '#lib/momox';
  import type { DueItem, Item } from '#lib/types';

  const link = bookmarklet(window.location.origin);

  let due = $state<DueItem[]>([]);
  let capture = $state<Capture | null>(null);
  let matches = $state<Item[]>([]);
  let price = $state<number>();
  let loading = $state(true);
  let busy = $state(false);
  let error = $state('');
  let message = $state('');
  let dragHint = $state(false);

  const fail = (err: unknown) => {
    error = err instanceof Error ? err.message : get(t)('common.error');
  };

  async function load() {
    loading = true;
    error = '';
    try {
      due = await api<DueItem[]>('/items/prices/due?platform=momox');
      if (capture) {
        const ean = toEan(capture.ean);
        const same = (await api<Item[]>('/items')).filter((i) => toEan(i.identifier) === ean);
        const forSale = same.filter((i) => i.status === 'forsale');
        matches = forSale.length ? forSale : same;
      }
    } catch (err) {
      fail(err);
    } finally {
      loading = false;
    }
  }

  onMount(() => {
    capture = parseCapture(window.location.hash);
    price = capture?.price;
    void load();
  });

  async function submit(path: string, ids: number[], body: object) {
    busy = true;
    error = '';
    message = '';
    try {
      for (const id of ids) {
        await api(`/items/${id}/prices${path}`, { method: 'POST', body: JSON.stringify(body) });
      }
      capture = null;
      matches = [];
      // Drop the fragment so that a reload does not offer the same price again.
      await goto('/momox', { replaceState: true });
      await load();
      if (!error) message = get(t)('common.saved');
    } catch (err) {
      fail(err);
    } finally {
      busy = false;
    }
  }

  const notBought = (ids: number[]) => submit('/not-bought', ids, { platform: 'momox' });

  function save(event: SubmitEvent) {
    event.preventDefault();
    if (busy || !price) return;
    void submit('', matches.map((i) => i.id), { platform: 'momox', price });
  }
</script>

<svelte:head><title>mybib – {$t('momox.title')}</title></svelte:head>

<div class="page-header">
  <div>
    <h1>{$t('momox.title')}</h1>
    <p class="page-subtitle">{$t('momox.subtitle')}</p>
  </div>
</div>

{#if error}
  <div class="banner banner-error" role="alert">
    {error} <button class="btn btn-sm" type="button" onclick={load}>{$t('common.retry')}</button>
  </div>
{/if}
{#if message}<div class="banner banner-success" role="status">{message}</div>{/if}

<div class="stack">
  {#if capture && !loading && !error}
    <section class="card card-pad" id="capture">
      <div class="section-head"><h2>{$t('momox.confirm')}</h2></div>
      <p>{capture.title || '—'} <span class="price-sub mono">{capture.ean}</span></p>
      {#if matches.length === 0}
        <p class="lookup-error" role="alert">{$t('momox.noMatch')}</p>
      {:else}
        <p class="field-hint">
          {$t('momox.savesTo')} <strong>{matches.map((i) => i.title).join(', ')}</strong>
        </p>
        {#if capture.price === undefined}
          <p class="lookup-error" role="alert">{$t('momox.noPrice')}</p>
        {/if}
        <form onsubmit={save}>
          <div class="field">
            <label for="momox-price">{$t('item.price')} (€)</label>
            <input id="momox-price" class="input" type="number" required min="0.01" max="9999.99"
              step="0.01" disabled={busy} bind:value={price} />
          </div>
          <div class="actions" style="margin-top: 0.75rem;">
            <button class="btn btn-primary" type="submit" disabled={busy}>{$t('common.save')}</button>
            <button class="btn" type="button" disabled={busy}
              onclick={() => notBought(matches.map((i) => i.id))}>{$t('momox.notBought')}</button>
          </div>
        </form>
      {/if}
    </section>
  {/if}

  <section class="card card-pad">
    <div class="section-head"><h2>{$t('momox.due')} ({due.length})</h2></div>
    {#if loading}
      <p role="status">{$t('common.loading')}</p>
    {:else if due.length === 0}
      <p class="field-hint">{$t('momox.empty')}</p>
    {:else}
      <div class="table-scroll">
        <table class="history-table">
          <tbody>
            {#each due as entry (entry.id)}
              <tr>
                <td>
                  <a href={`/items/${entry.id}`}>{entry.title}</a>
                  <div class="price-sub">
                    {entry.last_price === null
                      ? $t('item.noSnapshotsYet')
                      : `${formatPrice(entry.last_price, 'EUR', localeFor($lang))} · ${formatDateTime(entry.last_price_at, localeFor($lang))}`}
                  </div>
                </td>
                <td>
                  <div class="actions">
                    <a class="btn btn-primary btn-sm" href={momoxUrl(entry.identifier)}
                      rel="noreferrer">{$t('momox.open')}</a>
                    <button class="btn btn-sm" type="button" disabled={busy}
                      onclick={() => notBought([entry.id])}>{$t('momox.notBought')}</button>
                  </div>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
  </section>

  <section class="card card-pad">
    <div class="section-head"><h2>{$t('momox.setup')}</h2></div>
    <p>{$t('momox.setupHint')}</p>
    <p style="margin: 0.75rem 0;">
      <a class="btn" id="bookmarklet" href={link}
        onclick={(event) => { event.preventDefault(); dragHint = true; }}>{$t('momox.bookmark')}</a>
    </p>
    {#if dragHint}<p class="lookup-message" role="status">{$t('momox.dragHint')}</p>{/if}
    <label class="field-hint" for="bookmark-code">{$t('momox.copy')}</label>
    <input class="input mono" id="bookmark-code" readonly value={link}
      onfocus={(event) => event.currentTarget.select()} />
  </section>
</div>
