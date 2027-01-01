import { api, ApiError } from './api';
import type { AuthStatus } from './types';

export const authState = $state<{
  loaded: boolean;
  authenticated: boolean;
  password_configured: boolean;
  has_passkeys: boolean;
}>({
  loaded: false,
  authenticated: false,
  password_configured: true,
  has_passkeys: false
});

export async function loadAuth(): Promise<void> {
  try {
    const status = await api<AuthStatus>('/auth/status');
    authState.authenticated = status.authenticated;
    authState.password_configured = status.password_configured;
    authState.has_passkeys = status.has_passkeys;
  } catch {
    authState.authenticated = false;
  } finally {
    authState.loaded = true;
  }
}

export async function logout(): Promise<void> {
  try {
    await api('/auth/logout', { method: 'POST' });
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 401)) throw err;
  }
  authState.authenticated = false;
}
