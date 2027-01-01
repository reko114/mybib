<script lang="ts">
  import { onMount } from 'svelte';
  import { get } from 'svelte/store';
  import { goto } from '$app/navigation';
  import { startAuthentication } from '@simplewebauthn/browser';
  import { api, ApiError } from '#lib/api';
  import { authState, loadAuth } from '#lib/auth.svelte';
  import { t } from '#lib/i18n';
  import type { AuthStatus, ChallengeResponse } from '#lib/types';

  const tr = (key: string, vars?: Record<string, string | number>) => get(t)(key, vars);

  let password = $state('');
  let error = $state('');
  let busy = $state(false);
  let passkeyBusy = $state(false);

  onMount(() => {
    void loadAuth();
  });

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (busy) return;
    busy = true;
    error = '';
    try {
      const status = await api<AuthStatus>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ password })
      });
      authState.authenticated = status.authenticated;
      authState.has_passkeys = status.has_passkeys;
      await goto('/', { replaceState: true });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        error = tr('login.wrong');
      } else {
        error = err instanceof Error ? err.message : tr('common.error');
      }
    } finally {
      busy = false;
    }
  }

  async function passkeyLogin() {
    if (passkeyBusy) return;
    passkeyBusy = true;
    error = '';
    try {
      const challenge = await api<ChallengeResponse>('/auth/passkeys/login/options', {
        method: 'POST'
      });
      const credential = await startAuthentication({
        optionsJSON: challenge.options as unknown as Parameters<
          typeof startAuthentication
        >[0]['optionsJSON']
      });
      const status = await api<AuthStatus>('/auth/passkeys/login/verify', {
        method: 'POST',
        body: JSON.stringify({ challenge_id: challenge.challenge_id, credential })
      });
      authState.authenticated = status.authenticated;
      authState.has_passkeys = status.has_passkeys;
      await goto('/', { replaceState: true });
    } catch (err) {
      error = err instanceof Error ? `${tr('common.error')} ${err.message}` : tr('common.error');
    } finally {
      passkeyBusy = false;
    }
  }
</script>

<div class="login-wrap">
  <section class="card login-card">
    <div class="login-logo" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
        <path d="M5 4h9a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4Z" />
        <path d="M5 17a3 3 0 0 1 3-3h9" />
      </svg>
    </div>
    <h1>{$t('login.title')}</h1>
    <p class="page-subtitle">{$t('login.subtitle')}</p>

    {#if !authState.password_configured}
      <div class="banner banner-error" style="margin-top: 1rem;">{$t('login.noPassword')}</div>
    {/if}

    {#if error}
      <div class="banner banner-error" role="alert" style="margin-top: 1rem;">{error}</div>
    {/if}

    {#if authState.password_configured}
      <form onsubmit={submit}>
        <div class="field">
          <label for="password">{$t('login.password')}</label>
          <input
            id="password"
            class="input"
            type="password"
            autocomplete="current-password"
            required
            placeholder={$t('login.passwordPlaceholder')}
            bind:value={password}
          />
        </div>
        <button class="btn btn-primary" type="submit" disabled={busy || passkeyBusy}>
          {#if busy}<span class="spinner" aria-hidden="true"></span>{/if}
          {busy ? $t('login.working') : $t('login.submit')}
        </button>
      </form>
    {/if}

    {#if authState.has_passkeys}
      <div class="divider">{$t('login.passkey')}</div>
      <button
        class="btn"
        type="button"
        style="width: 100%;"
        onclick={passkeyLogin}
        disabled={passkeyBusy || busy}
      >
        {#if passkeyBusy}<span class="spinner" aria-hidden="true"></span>{/if}
        {$t('login.passkey')}
      </button>
    {/if}

    <p class="field-hint" style="margin-top: 1rem;">{$t('login.passkeyHint')}</p>
  </section>
</div>
