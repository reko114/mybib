<script lang="ts">
  import { onDestroy, onMount, untrack } from 'svelte';
  import { api, ApiError } from './api';
  import { rebuySearchUrl } from './barcode';
  import IsbnScanner from './IsbnScanner.svelte';
  import { t } from './i18n';
  import type {
    IsbnLookupResponse,
    ItemInput,
    MediaType,
    ItemStatus,
    SuggestionsResponse
  } from './types';

  let {
    initial = {},
    submitLabel,
    busy = false,
    onSubmit
  }: {
    initial?: Partial<ItemInput>;
    submitLabel: string;
    busy?: boolean;
    onSubmit: (input: ItemInput) => Promise<void> | void;
  } = $props();

  interface FormState {
    media_type: MediaType;
    title: string;
    creator: string;
    publisher: string;
    year: number | undefined;
    identifier: string;
    rebuy_url: string;
    edition: string;
    condition: string;
    status: ItemStatus;
    purchase_price: number | undefined;
    purchase_date: string;
    location: string;
    notes: string;
    tags: string;
    source: string;
    owner: string;
    sale_price: number | undefined;
    sale_date: string;
    buyer: string;
    invoice_number: string;
  }

  const REBUY_PATTERN =
    '\\s*https://(www\\.)?rebuy\\.de/verkaufen/[A-Za-z0-9\\-]+/[A-Za-z0-9._~%\\-]+_[0-9]+([?#].*)?';
  const tr = $derived($t);

  const form = $state<FormState>(
    untrack(() => ({
      media_type: initial.media_type ?? 'book',
      title: initial.title ?? '',
      creator: initial.creator ?? '',
      publisher: initial.publisher ?? '',
      year: initial.year ?? undefined,
      identifier: initial.identifier ?? '',
      rebuy_url: initial.rebuy_url ?? '',
      edition: initial.edition ?? '',
      condition: initial.condition ?? 'used',
      status: initial.status ?? 'owned',
      purchase_price: initial.purchase_price ?? undefined,
      purchase_date: initial.purchase_date ?? '',
      location: initial.location ?? '',
      notes: initial.notes ?? '',
      tags: initial.tags ?? '',
      source: initial.source ?? '',
      owner: initial.owner ?? '',
      sale_price: initial.sale_price ?? undefined,
      sale_date: initial.sale_date ?? '',
      buyer: initial.buyer ?? '',
      invoice_number: initial.invoice_number ?? ''
    }))
  );

  const mediaTypes: MediaType[] = [
    'book',
    'dvd',
    'bluray',
    'cd',
    'game',
    'manga',
    'map',
    'other'
  ];
  const statuses: ItemStatus[] = [
    'owned',
    'wishlist',
    'forsale',
    'sold',
    'lent',
    'disposed'
  ];
  const conditions = ['used', 'like_new', 'new', 'damaged'];

  let suggestions = $state<SuggestionsResponse>({ source: [], owner: [] });

  onMount(async () => {
    try {
      suggestions = await api<SuggestionsResponse>('/items/suggestions');
    } catch {
      // suggestions are optional
    }
  });

  let showScanner = $state(false);
  let lookupBusy = $state(false);
  let lookupMessage = $state('');
  let lookupError = $state('');
  let pending: AbortController | undefined;
  let autoFilled: IsbnLookupResponse | undefined;
  let mediaTypeSelected = untrack(() => initial.media_type !== undefined);
  let changed = false;

  onDestroy(() => pending?.abort());

  function identifierChanged() {
    pending?.abort();
    lookupBusy = false;
    changed = true;
    lookupMessage = lookupError = '';
    if (autoFilled) {
      for (const key of ['title', 'creator', 'publisher'] as const) {
        if (form[key] === autoFilled[key]) form[key] = '';
      }
      if (form.year === autoFilled.year) form.year = undefined;
      if (!mediaTypeSelected) form.media_type = 'book';
      autoFilled = undefined;
    }
  }

  async function lookupMetadata() {
    if (busy || lookupBusy) return;
    changed = false;
    const identifier = form.identifier.replace(/[\s-]/g, '').toUpperCase();
    lookupMessage = '';
    lookupError = '';
    if (!identifier) {
      lookupError = tr('lookup.needIdentifier');
      return;
    }
    if (!/^(?:\d{8}|\d{9}[\dX]|\d{12,13})$/.test(identifier)) {
      lookupError = tr('lookup.invalid');
      return;
    }
    const request = new AbortController();
    pending = request;
    lookupBusy = true;
    try {
      const meta = await api<IsbnLookupResponse>(
        `/metadata/isbn/${identifier}`, { signal: request.signal }
      );
      if (request.signal.aborted) return;
      form.identifier = meta.identifier;
      autoFilled ??= { ...meta, title: '', creator: '', publisher: '', year: null };
      for (const key of ['title', 'creator', 'publisher'] as const) {
        if (!form[key].trim() && meta[key]) form[key] = autoFilled[key] = meta[key];
      }
      if (form.year == null && meta.year != null) form.year = autoFilled.year = meta.year;
      if (!mediaTypeSelected) form.media_type = meta.media_type;
      lookupMessage = tr('lookup.found', { source: meta.source });
    } catch (err) {
      if (request.signal.aborted) return;
      if (err instanceof ApiError && err.status === 404) {
        lookupError = tr('lookup.notFound');
      } else if (err instanceof ApiError && err.status === 400) {
        lookupError = tr('lookup.invalid');
      } else {
        lookupError = tr('lookup.unavailable');
      }
    } finally {
      if (pending === request) {
        pending = undefined;
        lookupBusy = false;
      }
    }
  }

  async function handleDetected(value: string) {
    identifierChanged();
    form.identifier = value;
    showScanner = false;
    await lookupMetadata();
  }

  async function handleSubmit(event: SubmitEvent) {
    event.preventDefault();
    if (lookupBusy || busy) return;
    showScanner = false;
    const payload: ItemInput = {
      media_type: form.media_type,
      title: form.title.trim(),
      creator: form.creator.trim(),
      publisher: form.publisher.trim(),
      year: form.year ?? null,
      identifier: form.identifier.trim(),
      rebuy_url: form.rebuy_url.trim(),
      edition: form.edition.trim(),
      condition: form.condition,
      status: form.status,
      purchase_price: form.purchase_price ?? null,
      purchase_date: form.purchase_date || null,
      location: form.location.trim(),
      notes: form.notes.trim(),
      tags: form.tags.trim(),
      source: form.source.trim(),
      owner: form.owner.trim(),
      sale_price: form.sale_price ?? null,
      sale_date: form.sale_date || null,
      buyer: form.buyer.trim(),
      invoice_number: form.invoice_number.trim()
    };
    await onSubmit(payload);
  }
</script>

<form onsubmit={handleSubmit}>
  <div class="form-grid">
    <div class="field">
      <label for="media_type">{tr('form.mediaType')}</label>
      <select id="media_type" class="select" bind:value={form.media_type}
        onchange={() => (mediaTypeSelected = true)}>
        {#each mediaTypes as type}
          <option value={type}>{tr(`media.${type}`)}</option>
        {/each}
      </select>
    </div>

    <div class="field">
      <label for="status">{tr('form.status')}</label>
      <select id="status" class="select" bind:value={form.status}>
        {#each statuses as status}
          <option value={status}>{tr(`status.${status}`)}</option>
        {/each}
      </select>
    </div>

    <div class="field span-2">
      <label for="title">{tr('form.title')} *</label>
      <input
        id="title"
        class="input"
        required
        pattern=".*\S.*"
        maxlength="500"
        placeholder={tr('form.titlePlaceholder')}
        bind:value={form.title}
      />
    </div>

    <div class="field">
      <label for="creator">{tr('form.creator')}</label>
      <input
        id="creator"
        class="input"
        maxlength="300"
        placeholder={tr('form.creatorPlaceholder')}
        bind:value={form.creator}
      />
    </div>

    <div class="field">
      <label for="publisher">{tr('form.publisher')}</label>
      <input id="publisher" class="input" maxlength="300" bind:value={form.publisher} />
    </div>

    <div class="field">
      <label for="source">{tr('form.source')}</label>
      <input
        id="source"
        class="input"
        list="source-suggestions"
        maxlength="200"
        placeholder={tr('form.sourcePlaceholder')}
        bind:value={form.source}
      />
      <datalist id="source-suggestions">
        {#each suggestions.source as value}
          <option value={value}></option>
        {/each}
      </datalist>
    </div>

    <div class="field">
      <label for="owner">{tr('form.owner')}</label>
      <input
        id="owner"
        class="input"
        list="owner-suggestions"
        maxlength="200"
        placeholder={tr('form.ownerPlaceholder')}
        bind:value={form.owner}
      />
      <datalist id="owner-suggestions">
        {#each suggestions.owner as value}
          <option value={value}></option>
        {/each}
      </datalist>
    </div>

    <div class="field span-2">
      <label for="identifier">{tr('form.identifier')}</label>
      <input
        id="identifier"
        class="input"
        maxlength="64"
        placeholder={tr('form.identifierPlaceholder')}
        bind:value={form.identifier}
        oninput={identifierChanged}
        onblur={() => {
          if (changed && form.identifier.trim()) void lookupMetadata();
        }}
        onkeydown={(event) => {
          if (event.key === 'Enter' && !event.isComposing) {
            event.preventDefault();
            void lookupMetadata();
          }
        }}
      />
      <div class="inline-actions">
        <button
          class="btn btn-sm"
          type="button"
          onclick={() => (showScanner = !showScanner)}
        >
          {showScanner ? tr('common.close') : tr('scan.open')}
        </button>
        <button
          class="btn btn-sm"
          type="button"
          onclick={() => lookupMetadata()}
          disabled={lookupBusy || busy}
        >
          {#if lookupBusy}<span class="spinner" aria-hidden="true"></span>{/if}
          {lookupBusy ? tr('lookup.busy') : tr('lookup.search')}
        </button>
      </div>
      {#if lookupMessage}
        <p class="lookup-message" role="status">{lookupMessage}</p>
      {/if}
      {#if lookupError}
        <p class="lookup-error" role="alert">{lookupError}</p>
      {/if}
      <p class="field-hint">{tr('form.identifierHint')}</p>
      {#if showScanner}
        <IsbnScanner onDetected={handleDetected} />
      {/if}
    </div>

    <div class="field span-2">
      <label for="rebuy_url">{tr('form.rebuyUrl')}</label>
      <input
        id="rebuy_url"
        class="input"
        type="url"
        maxlength="500"
        pattern={REBUY_PATTERN}
        title={tr('form.rebuyUrlFormat')}
        placeholder="https://www.rebuy.de/verkaufen/…/…_123"
        bind:value={form.rebuy_url}
      />
      <p class="field-hint">
        {tr('form.rebuyUrlHint')}
        <a href={rebuySearchUrl(form.identifier)} target="_blank" rel="noopener noreferrer">
          {tr('form.rebuySearch')} ↗
        </a>
      </p>
    </div>

    <div class="field">
      <label for="year">{tr('form.year')}</label>
      <input id="year" class="input" type="number" min="0" max="3000" bind:value={form.year} />
    </div>

    <div class="field">
      <label for="edition">{tr('form.edition')}</label>
      <input id="edition" class="input" maxlength="120" bind:value={form.edition} />
    </div>

    <div class="field">
      <label for="condition">{tr('form.condition')}</label>
      <select id="condition" class="select" bind:value={form.condition}>
        {#each conditions as condition}
          <option value={condition}>{tr(`condition.${condition}`)}</option>
        {/each}
      </select>
    </div>

    <div class="field">
      <label for="purchase_price">{tr('form.purchasePrice')}</label>
      <input
        id="purchase_price"
        class="input"
        type="number"
        min="0"
        step="0.01"
        bind:value={form.purchase_price}
      />
    </div>

    <div class="field">
      <label for="purchase_date">{tr('form.purchaseDate')}</label>
      <input id="purchase_date" class="input" type="date" bind:value={form.purchase_date} />
    </div>

    {#if form.status === 'sold'}
      <div class="span-2 sale-section-head">
        <h3>{tr('form.saleSection')}</h3>
      </div>
      <div class="field">
        <label for="sale_price">{tr('form.salePrice')}</label>
        <input
          id="sale_price"
          class="input"
          type="number"
          min="0"
          step="0.01"
          bind:value={form.sale_price}
        />
      </div>
      <div class="field">
        <label for="sale_date">{tr('form.saleDate')}</label>
        <input id="sale_date" class="input" type="date" bind:value={form.sale_date} />
      </div>
      <div class="field">
        <label for="buyer">{tr('form.buyer')}</label>
        <input
          id="buyer"
          class="input"
          maxlength="200"
          placeholder={tr('form.buyerPlaceholder')}
          bind:value={form.buyer}
        />
      </div>
      <div class="field">
        <label for="invoice_number">{tr('form.invoiceNumber')}</label>
        <input
          id="invoice_number"
          class="input"
          maxlength="120"
          bind:value={form.invoice_number}
        />
      </div>
    {/if}

    <div class="field">
      <label for="location">{tr('form.location')}</label>
      <input
        id="location"
        class="input"
        maxlength="200"
        placeholder={tr('form.locationPlaceholder')}
        bind:value={form.location}
      />
    </div>

    <div class="field">
      <label for="tags">{tr('form.tags')}</label>
      <input
        id="tags"
        class="input"
        maxlength="300"
        placeholder={tr('form.tagsPlaceholder')}
        bind:value={form.tags}
      />
    </div>

    <div class="field span-2">
      <label for="notes">{tr('form.notes')}</label>
      <textarea id="notes" class="textarea" bind:value={form.notes}></textarea>
    </div>
  </div>

  <div class="actions" style="margin-top: 1rem; justify-content: flex-end;">
    <button class="btn btn-primary" type="submit" disabled={busy || lookupBusy}>
      {#if busy}<span class="spinner" aria-hidden="true"></span>{/if}
      {submitLabel}
    </button>
  </div>
</form>
