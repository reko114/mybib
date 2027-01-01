export type MediaType = 'book' | 'dvd' | 'bluray' | 'cd' | 'game' | 'manga' | 'map' | 'other';
export type ItemStatus = 'owned' | 'wishlist' | 'forsale' | 'sold' | 'lent' | 'disposed';
export type Platform = 'rebuy' | 'momox';

export interface Item {
  id: number;
  media_type: MediaType;
  title: string;
  creator: string;
  publisher: string;
  year: number | null;
  identifier: string;
  rebuy_url: string;
  edition: string;
  condition: string;
  status: ItemStatus;
  purchase_price: number | null;
  purchase_date: string | null;
  location: string;
  notes: string;
  tags: string;
  source: string;
  owner: string;
  sale_price: number | null;
  sale_date: string | null;
  buyer: string;
  invoice_number: string;
  cover_url: string | null;
  created_at: string;
  updated_at: string;
}

export type ItemInput = Omit<Item, 'id' | 'cover_url' | 'created_at' | 'updated_at'>;

export interface PriceSnapshot {
  source: 'legacy' | 'manual' | 'provider';
  id: number;
  item_id: number;
  platform: Platform | string;
  price: number;
  currency: string;
  condition: string;
  url: string;
  available: boolean;
  fetched_at: string;
}

export interface DueItem {
  id: number;
  title: string;
  identifier: string;
  last_price: number | null;
  last_price_at: string | null;
}

export interface PriceOffer {
  title: string;
  price: number;
  currency: string;
  condition: string;
  url: string;
  available: boolean;
}

export interface PriceCheckPlatformResult {
  platform: string;
  status: 'ok' | 'no_results' | 'no_link' | 'error' | 'disabled';
  error?: string | null;
  offers: PriceOffer[];
}

export interface PriceCheckResponse {
  results: PriceCheckPlatformResult[];
  snapshots: PriceSnapshot[];
}

export interface Passkey {
  id: number;
  name: string;
  created_at: string;
  last_used_at: string | null;
}

export interface AuthStatus {
  authenticated: boolean;
  password_configured: boolean;
  has_passkeys: boolean;
}

export interface ChallengeResponse {
  challenge_id: string;
  options: Record<string, unknown>;
}

export interface AppSettings {
  enabled_platforms: Platform[];
  price_check_interval_days: number;
  price_paused_until: Record<string, string>;
  price_check_items: number;
}

export interface CsvImportError {
  row: number;
  message: string;
}

export interface CsvImportResult {
  imported: number;
  failed: number;
  errors: CsvImportError[];
}

export interface SuggestionsResponse {
  source: string[];
  owner: string[];
}

export interface IsbnLookupResponse {
  identifier: string;
  media_type: MediaType;
  title: string;
  creator: string;
  publisher: string;
  year: number | null;
  source: string;
}
