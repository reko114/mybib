<script lang="ts">
  import { onMount } from 'svelte';
  import { get } from 'svelte/store';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { api } from '#lib/api';
  import Cover from '#lib/Cover.svelte';
  import ItemForm from '#lib/ItemForm.svelte';
  import { t, lang } from '#lib/i18n';
  import { formatDate, formatDateTime, formatPrice, localeFor } from '#lib/format';
  import type {
    Item,
    ItemInput,
    PriceCheckResponse,
    PriceSnapshot
  } from '#lib/types';

  const tr = (key: string, vars?: Record<string, string | number>) => get(t)(key, vars);
  const platformLabel = (platform: string) => tr(`platform.${platform}`);

  const itemId = $derived(Number(page.params.id));

  let item = $state<Item | null>(null);
  let prices = $state<PriceSnapshot[]>([]);
  let loading = $state(true);
  let error = $state('');
  let message = $state('');
  let editing = $state(false);
  let saving = $state(false);
  let checking = $state(false);
  let checkResult = $state<PriceCheckResponse | null>(null);
  let coverBusy = $state(false);
  let coverError = $state('');
  let coverMessage = $state('');

  async function load() {
    loading = true;
    error = '';
    try {
      [item, prices] = await Promise.all([
        api<Item>(`/items/${itemId}`),
        api<PriceSnapshot[]>(`/items/${itemId}/prices`)
      ]);
    } catch (err) {
      error = err instanceof Error ? err.message : tr('common.error');
    } finally {
      loading = false;
    }
  }

  onMount(load);

  async function saveItem(input: ItemInput) {
    saving = true;
    error = '';
    message = '';
    try {
      item = await api<Item>(`/items/${itemId}`, {
        method: 'PUT',
        body: JSON.stringify(input)
      });
      editing = false;
      message = tr('item.saved');
    } catch (err) {
      error = err instanceof Error ? err.message : tr('common.error');
    } finally {
      saving = false;
    }
  }

  async function deleteItem() {
    if (!confirm(tr('item.deleteConfirm'))) return;
    error = '';
    try {
      await api(`/items/${itemId}`, { method: 'DELETE' });
      await goto('/', { replaceState: true });
    } catch (err) {
      error = err instanceof Error ? err.message : tr('common.error');
    }
  }

  async function checkPrices() {
    checking = true;
    error = '';
    message = '';
    try {
      checkResult = await api<PriceCheckResponse>(`/items/${itemId}/prices/check`, {
        method: 'POST'
      });
      prices = await api<PriceSnapshot[]>(`/items/${itemId}/prices`);
      message = tr('item.priceCheckDone');
    } catch (err) {
      error = err instanceof Error ? err.message : tr('common.error');
    } finally {
      checking = false;
    }
  }

  async function uploadCover(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    coverBusy = true;
    coverError = '';
    coverMessage = '';
    const formData = new FormData();
    formData.append('file', file);
    try {
      item = await api<Item>(`/items/${itemId}/cover`, { method: 'POST', body: formData });
      coverMessage = tr('cover.uploaded');
    } catch (err) {
      coverError = err instanceof Error ? err.message : tr('cover.error');
    } finally {
      coverBusy = false;
      input.value = '';
    }
  }

  async function removeCover() {
    if (!confirm(tr('cover.removeConfirm'))) return;
    coverBusy = true;
    coverError = '';
    coverMessage = '';
    try {
      item = await api<Item>(`/items/${itemId}/cover`, { method: 'DELETE' });
      coverMessage = tr('cover.removed');
    } catch (err) {
      coverError = err instanceof Error ? err.message : tr('cover.error');
    } finally {
      coverBusy = false;
    }
  }

  const latestByPlatform = $derived.by(() => {
    const latest = new Map<string, PriceSnapshot>();
    for (const snapshot of prices) {
      if (!latest.has(snapshot.platform)) latest.set(snapshot.platform, snapshot);
    }
    return Array.from(latest.values());
  });
</script>

<svelte:head>
  <title>mybib – {item?.title ?? $t('item.details')}</title>
</svelte:head>

<div class="page-header">
  <div>
    <p class="field-hint" style="margin-bottom: 0.4rem;">
      <a href="/">← {$t('item.backToList')}</a>
    </p>
    <h1>{item?.title ?? $t('item.details')}</h1>
    {#if item?.creator}
      <p class="page-subtitle">{item.creator}</p>
    {/if}
  </div>
  {#if item}
    <div class="actions">
      <button class="btn btn-primary" type="button" onclick={checkPrices} disabled={checking}>
        {#if checking}<span class="spinner" aria-hidden="true"></span>{/if}
        {checking ? $t('item.priceCheckRunning') : $t('item.priceCheck')}
      </button>
      <button class="btn" type="button" onclick={() => (editing = !editing)}>
        {editing ? $t('common.close') : $t('item.edit')}
      </button>
      <button class="btn btn-danger" type="button" onclick={deleteItem}>
        {$t('item.delete')}
      </button>
    </div>
  {/if}
</div>

{#if error}
  <div class="banner banner-error" role="alert">{error}</div>
{/if}
{#if message}
  <div class="banner banner-success" role="status">{message}</div>
{/if}

{#if loading}
  <div class="empty-state">
    <span class="spinner" aria-hidden="true"></span>
    <p style="margin-top: 0.5rem;">{$t('common.loading')}</p>
  </div>
{:else if item}
  {#if editing}
    <section class="card card-pad" style="margin-bottom: 1.25rem;">
      <div class="section-head"><h2>{$t('item.edit')}</h2></div>
      {#key item.id}
        <ItemForm
          initial={item}
          submitLabel={$t('form.save')}
          busy={saving}
          onSubmit={saveItem}
        />
      {/key}
    </section>
  {/if}

  <div class="detail-layout">
    <div class="stack">
      <section class="card card-pad">
        <div class="section-head">
          <h2>{$t('cover.title')}</h2>
        </div>
        <div class="cover-detail">
          <Cover {item} size="large" />
          <div class="cover-controls">
            <p class="field-hint">{$t('cover.hint')}</p>
            <div class="actions" style="margin-top: 0.75rem;">
              <label class="btn btn-sm" for="cover-file">
                {item.cover_url ? $t('cover.replace') : $t('cover.upload')}
              </label>
              <input
                id="cover-file"
                class="visually-hidden"
                type="file"
                accept="image/jpeg,image/png,image/webp,image/gif"
                onchange={uploadCover}
                disabled={coverBusy}
              />
              {#if item.cover_url}
                <button
                  class="btn btn-danger btn-sm"
                  type="button"
                  onclick={removeCover}
                  disabled={coverBusy}
                >
                  {$t('cover.remove')}
                </button>
              {/if}
            </div>
            {#if coverBusy}
              <p class="field-hint" style="margin-top: 0.5rem;">
                <span class="spinner" aria-hidden="true"></span>
              </p>
            {/if}
            {#if coverError}
              <p class="lookup-error" role="alert" style="margin-top: 0.5rem;">{coverError}</p>
            {/if}
            {#if coverMessage}
              <p class="lookup-message" role="status" style="margin-top: 0.5rem;">
                {coverMessage}
              </p>
            {/if}
          </div>
        </div>
      </section>

      <section class="card card-pad">
        <div class="section-head">
          <h2>{$t('item.details')}</h2>
          <span class={`badge badge-${item.status}`}>{tr(`status.${item.status}`)}</span>
        </div>
        <dl class="meta-list">
          <dt>{$t('form.mediaType')}</dt>
          <dd>{tr(`media.${item.media_type}`)}</dd>
          <dt>{$t('item.author')}</dt>
          <dd>{item.creator || $t('item.unknown')}</dd>
          <dt>{$t('form.publisher')}</dt>
          <dd>{item.publisher || $t('item.unknown')}</dd>
          <dt>{$t('form.source')}</dt>
          <dd>{item.source || $t('item.unknown')}</dd>
          <dt>{$t('form.owner')}</dt>
          <dd>{item.owner || $t('item.unknown')}</dd>
          <dt>{$t('form.year')}</dt>
          <dd>{item.year ?? $t('item.unknown')}</dd>
          <dt>{$t('form.identifier')}</dt>
          <dd class="mono">{item.identifier || $t('item.unknown')}</dd>
          <dt>{$t('form.edition')}</dt>
          <dd>{item.edition || $t('item.unknown')}</dd>
          <dt>{$t('form.condition')}</dt>
          <dd>{tr(`condition.${item.condition}`) !== `condition.${item.condition}` ? tr(`condition.${item.condition}`) : item.condition || $t('item.unknown')}</dd>
          <dt>{$t('form.purchasePrice')}</dt>
          <dd>{formatPrice(item.purchase_price, 'EUR', localeFor($lang))}</dd>
          <dt>{$t('form.purchaseDate')}</dt>
          <dd>{formatDate(item.purchase_date, localeFor($lang))}</dd>
          {#if item.status === 'sold' || item.sale_price != null || item.sale_date || item.buyer || item.invoice_number}
            <dt>{$t('form.salePrice')}</dt>
            <dd>{formatPrice(item.sale_price, 'EUR', localeFor($lang))}</dd>
            <dt>{$t('form.saleDate')}</dt>
            <dd>{formatDate(item.sale_date, localeFor($lang))}</dd>
            <dt>{$t('form.buyer')}</dt>
            <dd>{item.buyer || $t('item.unknown')}</dd>
            <dt>{$t('form.invoiceNumber')}</dt>
            <dd>{item.invoice_number || $t('item.unknown')}</dd>
          {/if}
          <dt>{$t('form.location')}</dt>
          <dd>{item.location || $t('item.unknown')}</dd>
          <dt>{$t('form.tags')}</dt>
          <dd>
            {#if item.tags}
              {#each item.tags.split(',').map((tag) => tag.trim()).filter(Boolean) as tag}
                <span class="tag">{tag}</span>
              {/each}
            {:else}
              {$t('item.unknown')}
            {/if}
          </dd>
          <dt>{$t('item.notes')}</dt>
          <dd>{item.notes || $t('item.unknown')}</dd>
        </dl>
      </section>

      {#if checkResult}
        <section class="card card-pad">
          <div class="section-head"><h2>{$t('item.priceCheckResult')}</h2></div>
          <div class="price-platform-grid">
            {#each checkResult.results as result (result.platform)}
              <div class="price-card">
                <span class="platform">{platformLabel(result.platform)}</span>
                <span class="badge">
                  {tr(`platformStatus.${result.status}`)}
                </span>
                {#if result.status === 'error' && result.error}
                  <span class="price-sub">{result.error}</span>
                {/if}
                {#if result.offers.length > 0}
                  <ul class="offer-list">
                    {#each result.offers as offer, index (index)}
                      <li class="offer-item">
                        <span>
                          <strong>{formatPrice(offer.price, offer.currency, localeFor($lang))}</strong>
                          {#if offer.condition}<span class="price-sub"> · {offer.condition}</span>{/if}
                        </span>
                        {#if offer.url}
                          <a href={offer.url} target="_blank" rel="noopener noreferrer">
                            {$t('item.offerLink')}
                          </a>
                        {/if}
                      </li>
                    {/each}
                  </ul>
                {:else if result.status === 'no_results'}
                  <span class="price-sub">{$t('platformStatus.no_results')}</span>
                {/if}
              </div>
            {/each}
          </div>
        </section>
      {/if}
    </div>

    <div class="stack">
      <section class="card card-pad">
        <div class="section-head">
          <h2>{$t('item.latestPrices')}</h2>
        </div>
        {#if latestByPlatform.length === 0}
          <p class="field-hint">{$t('item.noPrices')}</p>
        {:else}
          <div class="price-platform-grid">
            {#each latestByPlatform as snapshot (snapshot.platform)}
              <div class="price-card">
                <span class="platform">{platformLabel(snapshot.platform)}</span>
                <span class="price-big">
                  {formatPrice(snapshot.price, snapshot.currency, localeFor($lang))}
                </span>
                <span class="price-sub">
                  {$t('item.fetchedAt')}: {formatDateTime(snapshot.fetched_at, localeFor($lang))}
                </span>
                {#if snapshot.url}
                  <a href={snapshot.url} target="_blank" rel="noopener noreferrer">
                    {$t('item.offerLink')}
                  </a>
                {/if}
              </div>
            {/each}
          </div>
        {/if}
      </section>

      <section class="card card-pad">
        <div class="section-head">
          <h2>{$t('item.priceHistory')}</h2>
        </div>
        {#if prices.length === 0}
          <p class="field-hint">{$t('item.historyEmpty')}</p>
        {:else}
          <div class="table-scroll">
            <table class="history-table">
              <thead>
                <tr>
                  <th>{$t('item.fetchedAt')}</th>
                  <th>{$t('item.platform')}</th>
                  <th>{$t('item.price')}</th>
                </tr>
              </thead>
              <tbody>
                {#each prices as snapshot (snapshot.id)}
                  <tr>
                    <td>{formatDateTime(snapshot.fetched_at, localeFor($lang))}</td>
                    <td>{platformLabel(snapshot.platform)}</td>
                    <td>{formatPrice(snapshot.price, snapshot.currency, localeFor($lang))}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/if}
      </section>
    </div>
  </div>
{:else}
  <div class="empty-state card">
    <h2>{$t('item.notFound')}</h2>
  </div>
{/if}
