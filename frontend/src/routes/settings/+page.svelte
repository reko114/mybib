<script lang="ts">
  import { onMount } from 'svelte';
  import { get } from 'svelte/store';
  import { startRegistration } from '@simplewebauthn/browser';
  import { api } from '#lib/api';
  import { lang, setLang, t, type Lang } from '#lib/i18n';
  import PriceLoadWarning from '#lib/PriceLoadWarning.svelte';
  import { formatDateTime, localeFor } from '#lib/format';
  import type { AppSettings, ChallengeResponse, Passkey, Platform } from '#lib/types';

  const tr = (key: string, vars?: Record<string, string | number>) => get(t)(key, vars);

  let loading = $state(true);
  let error = $state('');
  let message = $state('');
  let passkeyError = $state('');

  let enabledPlatforms = $state<Platform[]>([]);
  let pausedUntil = $state<Record<string, string>>({});
  let checkedItems = $state(0);
  let interval = $state<number>();
  let loaded = $state(false);
  let saving = $state(false);

  let passkeys = $state<Passkey[]>([]);
  let passkeyName = $state('');
  let passkeyBusy = $state(false);

  const allPlatforms: Platform[] = ['rebuy', 'momox'];

  async function load() {
    loading = true;
    error = '';
    try {
      const [settings, keys] = await Promise.all([
        api<AppSettings>('/settings'), api<Passkey[]>('/auth/passkeys')
      ]);
      enabledPlatforms = [...settings.enabled_platforms];
      interval = Math.min(30, Math.max(1, settings.price_check_interval_days));
      passkeys = keys;
      pausedUntil = settings.price_paused_until;
      checkedItems = settings.price_check_items;
      loaded = true;
    } catch (err) {
      error = err instanceof Error ? err.message : tr('common.error');
    } finally {
      loading = false;
    }
  }

  onMount(load);

  function togglePlatform(platform: Platform) {
    if (enabledPlatforms.includes(platform)) {
      enabledPlatforms = enabledPlatforms.filter((p) => p !== platform);
    } else {
      enabledPlatforms = [...enabledPlatforms, platform];
    }
  }

  async function saveSettings(event: SubmitEvent) {
    event.preventDefault();
    if (saving || !loaded) return;
    saving = true;
    error = '';
    message = '';
    try {
      const settings = await api<AppSettings>('/settings', {
        method: 'PUT',
        body: JSON.stringify({
          enabled_platforms: enabledPlatforms,
          price_check_interval_days: Number(interval)
        })
      });
      enabledPlatforms = [...settings.enabled_platforms];
      interval = Math.min(30, Math.max(1, settings.price_check_interval_days));
      pausedUntil = settings.price_paused_until;
      checkedItems = settings.price_check_items;
      message = tr('settings.saved');
    } catch (err) {
      error = err instanceof Error ? err.message : tr('common.error');
    } finally {
      saving = false;
    }
  }

  async function registerPasskey(event: SubmitEvent) {
    event.preventDefault();
    if (passkeyBusy) return;
    passkeyBusy = true;
    passkeyError = '';
    message = '';
    try {
      const challenge = await api<ChallengeResponse>('/auth/passkeys/register/options', {
        method: 'POST'
      });
      const credential = await startRegistration({
        optionsJSON: challenge.options as unknown as Parameters<
          typeof startRegistration
        >[0]['optionsJSON']
      });
      await api<Passkey>('/auth/passkeys/register/verify', {
        method: 'POST',
        body: JSON.stringify({
          challenge_id: challenge.challenge_id,
          credential,
          name: passkeyName.trim() || 'Passkey'
        })
      });
      passkeyName = '';
      passkeys = await api<Passkey[]>('/auth/passkeys');
      message = tr('settings.passkeyRegistered');
    } catch (err) {
      passkeyError = `${tr('settings.passkeyError')} ${
        err instanceof Error ? err.message : ''
      }`.trim();
    } finally {
      passkeyBusy = false;
    }
  }

  async function deletePasskey(id: number) {
    if (!confirm(tr('settings.deletePasskeyConfirm'))) return;
    passkeyError = '';
    try {
      await api(`/auth/passkeys/${id}`, { method: 'DELETE' });
      passkeys = await api<Passkey[]>('/auth/passkeys');
      message = tr('settings.passkeyDeleted');
    } catch (err) {
      passkeyError = err instanceof Error ? err.message : tr('common.error');
    }
  }

  function changeLanguage(value: string) {
    setLang(value as Lang);
  }
</script>

<svelte:head>
  <title>mybib – {$t('settings.title')}</title>
</svelte:head>

<div class="page-header">
  <div>
    <h1>{$t('settings.title')}</h1>
    <p class="page-subtitle">{$t('settings.subtitle')}</p>
  </div>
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
{:else if !loaded}
  <button class="btn" type="button" onclick={load}>{$t('common.retry')}</button>
{:else}
  <div class="settings-grid">
    <form class="card card-pad" onsubmit={saveSettings}>
      <div class="section-head"><h2>{$t('settings.platforms')}</h2></div>
      <PriceLoadWarning count={checkedItems} />
      <p class="field-hint">{$t('settings.platformsHint')}</p>
      <div style="margin-top: 0.6rem;">
        {#each allPlatforms as platform}
          <label class="checkbox-row">
            <input
              type="checkbox"
              checked={enabledPlatforms.includes(platform)}
              disabled={saving}
              onchange={() => togglePlatform(platform)}
            />
            <span>{$t(`platform.${platform}`)}</span>
            {#if pausedUntil[platform] && enabledPlatforms.includes(platform)}
              <span class="field-hint">{$t('settings.paused', {
                time: formatDateTime(pausedUntil[platform], localeFor($lang))
              })}</span>
            {/if}
          </label>
        {/each}
      </div>

      <p class="field-hint">{$t('settings.pricePolicy')}</p>
      <div class="field" style="margin-top: 1rem;">
        <label for="interval">{$t('settings.interval')}</label>
        <input
          id="interval"
          class="input"
          type="number"
          min="1"
          max="30"
          required
          disabled={saving}
          bind:value={interval}
        />
        <span class="field-hint">{$t('settings.intervalHint')}</span>
      </div>

      <div class="actions" style="margin-top: 1rem;">
        <button class="btn btn-primary" type="submit" disabled={saving}>
          {#if saving}<span class="spinner" aria-hidden="true"></span>{/if}
          {$t('settings.save')}
        </button>
      </div>
    </form>

    <section class="card card-pad">
      <div class="section-head"><h2>{$t('settings.passkeys')}</h2></div>
      <p class="field-hint">{$t('settings.passkeysHint')}</p>

      {#if passkeys.length === 0}
        <p class="field-hint" style="margin-top: 0.75rem;">{$t('settings.noPasskeys')}</p>
      {:else}
        <div class="passkey-list">
          {#each passkeys as passkey (passkey.id)}
            <div class="passkey-item">
              <div>
                <strong>{passkey.name}</strong>
                <div class="sub">
                  {$t('settings.passkeyCreated')}: {formatDateTime(
                    passkey.created_at,
                    localeFor($lang)
                  )}
                  · {passkey.last_used_at
                    ? `${$t('settings.passkeyLastUsed')}: ${formatDateTime(
                        passkey.last_used_at,
                        localeFor($lang)
                      )}`
                    : $t('settings.passkeyNeverUsed')}
                </div>
              </div>
              <button
                class="btn btn-danger btn-sm"
                type="button"
                onclick={() => deletePasskey(passkey.id)}
              >
                {$t('common.delete')}
              </button>
            </div>
          {/each}
        </div>
      {/if}

      {#if passkeyError}
        <div class="banner banner-error" role="alert">{passkeyError}</div>
      {/if}

      <form onsubmit={registerPasskey} style="margin-top: 0.75rem;">
        <div class="field">
          <label for="passkey-name">{$t('settings.passkeyName')}</label>
          <input
            id="passkey-name"
            class="input"
            maxlength="120"
            placeholder={$t('settings.passkeyNamePlaceholder')}
            bind:value={passkeyName}
          />
        </div>
        <div class="actions" style="margin-top: 0.75rem;">
          <button class="btn btn-primary" type="submit" disabled={passkeyBusy}>
            {#if passkeyBusy}<span class="spinner" aria-hidden="true"></span>{/if}
            {$t('settings.registerPasskey')}
          </button>
        </div>
      </form>
    </section>

    <section class="card card-pad">
      <div class="section-head"><h2>{$t('settings.language')}</h2></div>
      <p class="field-hint">{$t('settings.languageHint')}</p>
      <div class="field" style="margin-top: 0.75rem;">
        <label for="language">{$t('settings.language')}</label>
        <select
          id="language"
          class="select"
          value={$lang}
          onchange={(event) => changeLanguage(event.currentTarget.value)}
        >
          <option value="de">Deutsch</option>
          <option value="en">English</option>
        </select>
      </div>
    </section>

    <section class="card card-pad">
      <div class="section-head"><h2>{$t('settings.security')}</h2></div>
      <p class="field-hint">{$t('settings.securityHint')}</p>
    </section>
  </div>
{/if}
