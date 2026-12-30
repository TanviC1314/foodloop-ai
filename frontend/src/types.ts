// Mirrors the API schemas (see /api/docs). Decimal values arrive as strings.

export type Role = "owner" | "charity" | "admin";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
}

export interface Session {
  access_token: string;
  user: User;
}

export const BUSINESS_TYPES = ["cafe", "bakery", "grocery", "shop", "other"] as const;

export interface BusinessInput {
  name: string;
  business_type: (typeof BUSINESS_TYPES)[number];
  address: string;
  city: string;
  latitude?: number | null;
  longitude?: number | null;
}

export interface Business extends BusinessInput {
  id: number;
}

export const CATEGORIES = [
  "bakery",
  "dairy",
  "produce",
  "prepared_meals",
  "meat_fish",
  "pantry",
  "beverages",
  "other",
] as const;
export const UNITS = ["unit", "pack", "kg", "litre"] as const;
export const STORAGE = ["ambient", "chilled", "frozen"] as const;

export interface ProductInput {
  name: string;
  category: (typeof CATEGORIES)[number];
  unit: (typeof UNITS)[number];
  unit_price: string;
  storage: (typeof STORAGE)[number];
  is_donatable: boolean;
}

export interface Product extends ProductInput {
  id: number;
}

export type ExpiryStatus = "expired" | "expiring_soon" | "fresh";

export interface Batch {
  id: number;
  product: Product;
  quantity: string;
  received_date: string;
  expiry_date: string;
  days_to_expiry: number;
  expiry_status: ExpiryStatus;
}

export interface BatchInput {
  product_id: number;
  quantity: string;
  received_date: string;
  expiry_date: string;
}

export interface MovementInput {
  movement_type: "waste" | "adjustment";
  quantity: string;
  reason: string | null;
}

export interface Movement {
  id: number;
  batch_id: number;
  product_name: string;
  movement_type:
    "received" | "waste" | "adjustment" | "removal" | "donation_reserved" | "donation_released";
  quantity_delta: string;
  quantity_after: string;
  reason: string | null;
  created_at: string;
}

export interface ImportSummary {
  id: number;
  filename: string;
  created_at: string;
  rows_total: number;
  rows_imported: number;
  rows_duplicate: number;
  rows_rejected: number;
}

export interface ImportReport extends ImportSummary {
  ignored_columns: string[];
  issues: { row: number; kind: "error" | "duplicate"; message: string }[];
  issues_truncated: boolean;
  /** Stock imports only. */
  products_created?: string[];
}

export interface Sale {
  id: number;
  product_id: number;
  product_name: string;
  sale_date: string;
  quantity: string;
  unit_price: string | null;
  sold_out: boolean;
}

export type Action = "none" | "markdown" | "donate" | "remove" | "review";

export interface BatchOutlook {
  batch_id: number;
  quantity: string;
  expiry_date: string;
  predicted_surplus: string | null;
  action: Action;
  reason: string;
}

export interface ModelScore {
  model: string;
  mae: number;
  rmse: number;
  bias: number;
  observations: number;
}

export interface ProductForecast {
  product_id: number;
  product_name: string;
  unit: Product["unit"];
  status: "ok" | "insufficient_history";
  model_name: string | null;
  history_days: number;
  last_sale_date: string | null;
  mae: number | null;
  rmse: number | null;
  bias: number | null;
  model_scores: ModelScore[];
  predicted_demand: string | null;
  stock_quantity: string;
  predicted_surplus: string | null;
  daily_demand: { date: string; quantity: number }[];
  notes: string[];
  batches: BatchOutlook[];
}

export interface ForecastRun {
  id: number;
  as_of: string;
  horizon_days: number;
  created_at: string;
  products: ProductForecast[];
}

export interface CharityInput {
  name: string;
  registration_number: string;
  address: string;
  city: string;
  latitude?: number | null;
  longitude?: number | null;
  accepted_categories: Product["category"][];
  has_refrigeration: boolean;
  has_freezer: boolean;
  collect_from: string;
  collect_until: string;
  max_collections_per_day: number;
  max_travel_km: number;
}

export type VerificationStatus = "pending" | "verified" | "rejected";

export interface Charity extends Omit<CharityInput, "registration_number"> {
  id: number;
  /** Empty for charities that registered before verification existed. */
  registration_number: string | null;
  verification_status: VerificationStatus;
  verification_note: string | null;
}

export interface AdminCharity {
  id: number;
  name: string;
  registration_number: string | null;
  address: string;
  city: string;
  contact_name: string;
  contact_email: string;
  registered_at: string;
  status: VerificationStatus;
  note: string | null;
  decided_at: string | null;
  holding: number;
  same_number: number;
}

export interface AuditEntry {
  id: number;
  actor_name: string;
  action: string;
  target_type: string;
  target_id: number;
  detail: string;
  created_at: string;
}

export type DonationStatus =
  | "available"
  | "accepted"
  | "collection_scheduled"
  | "collected"
  | "completed"
  | "cancelled"
  | "expired";

export interface DonationInput {
  batch_id: number;
  quantity: string;
  pickup_from: string;
  pickup_until: string;
  notes: string | null;
  food_safety_confirmed: true;
}

interface DonatedFood {
  id: number;
  product_name: string;
  category: Product["category"];
  storage: Product["storage"];
  unit: Product["unit"];
  quantity: string;
  expiry_date: string;
  pickup_from: string;
  pickup_until: string;
  notes: string | null;
}

export interface Donation extends DonatedFood {
  batch_id: number;
  status: DonationStatus;
  created_at: string;
  history: {
    from_status: DonationStatus | null;
    to_status: DonationStatus;
    changed_by: string | null;
    note: string | null;
    created_at: string;
  }[];
  collection: {
    charity_name: string;
    address: string;
    city: string;
    scheduled_at: string | null;
    collector_name: string | null;
  } | null;
  overdue: boolean;
}

export interface Claim extends DonatedFood {
  request_status: "active" | "withdrawn" | "cancelled";
  status: DonationStatus | null;
  business_name: string;
  city: string;
  address: string | null;
  scheduled_at: string | null;
  collector_name: string | null;
  first_collection_from: string | null;
  overdue: boolean;
  closing_note: string | null;
  reported: boolean;
}

export type Blocker = "city" | "distance" | "category" | "storage" | "hours" | "booked";

export interface MatchInfo {
  reasons: string[];
  first_collection_from: string;
  first_collection_until: string;
  distance_km: number | null;
}

export interface AvailableDonation extends DonatedFood {
  business_name: string;
  city: string;
  match: MatchInfo;
  reported: boolean;
}

interface Unmatched {
  not_matched_count: number;
  not_matched: Partial<Record<Blocker, number>>;
}

export interface AvailableDonations extends Unmatched {
  listings: AvailableDonation[];
}

export interface CharityMatch extends MatchInfo {
  charity_id: number;
  charity_name: string;
  city: string;
  score: number;
  score_parts: { label: string; points: number; maximum: number }[];
}

export interface ListingMatches extends Unmatched {
  matches: CharityMatch[];
}

export interface UnitTotal {
  unit: Product["unit"];
  quantity: string;
}

export interface Dashboard {
  as_of: string;
  at_risk: {
    expired: number;
    expiring_soon: number;
    batches: {
      batch_id: number;
      product_name: string;
      unit: Product["unit"];
      quantity: string;
      expiry_date: string;
      days_to_expiry: number;
      expiry_status: ExpiryStatus;
    }[];
  };
  surplus: {
    forecast_at: string;
    horizon_days: number;
    outdated: boolean;
    total_value: string;
    totals: UnitTotal[];
    products: { product_name: string; unit: Product["unit"]; quantity: string; value: string }[];
    unknown_products: number;
  } | null;
  donations: {
    open: number;
    held: number;
    collected: number;
    completed: number;
    overdue: number;
    rescued: UnitTotal[];
    accepted: number;
    decided: number;
    acceptance_rate: number | null;
  };
  weekly_collections: { week_start: string; donations: number }[];
}

export type NotificationType =
  | "new_match"
  | "donation_accepted"
  | "collection_scheduled"
  | "collection_reminder"
  | "claim_withdrawn"
  | "donation_cancelled"
  | "charity_verified"
  | "charity_rejected"
  | "listing_removed"
  | "report_decided";

/** Named so as not to hide the browser's own `Notification`. */
export interface AppNotification {
  id: number;
  type: NotificationType;
  title: string;
  body: string;
  listing_id: number | null;
  read: boolean;
  created_at: string;
  still_available: boolean | null;
}

export interface Notifications {
  unread_count: number;
  notifications: AppNotification[];
}

export interface OutcomeGroup {
  name: string;
  listed: number;
  settled: number;
  collected: number;
}

export interface DonationAnalytics {
  as_of: string;
  since: string | null;
  listed: number;
  outcomes: Record<
    "collected" | "unclaimed" | "fell_through" | "cancelled" | "waiting" | "held",
    number
  >;
  settled: number;
  collection_rate: number | null;
  rescued: UnitTotal[];
  rescued_value: string;
  accepted: number;
  median_hours_to_accept: number | null;
  median_hours_to_collect: number | null;
  withdrawals: number;
  by_window: OutcomeGroup[];
  by_category: OutcomeGroup[];
  by_charity: { name: string; collected: number; held: number; withdrawn: number }[];
  by_product: (OutcomeGroup & { unit: Product["unit"]; quantity_collected: string })[] | null;
  by_city: OutcomeGroup[] | null;
}

export type ReportReason = "food_safety" | "inaccurate" | "unavailable" | "other";
export type ReportStatus = "open" | "dismissed" | "upheld";

export interface Page<T> {
  total: number;
  items: T[];
}

export interface AdminSummary {
  pending_charities: number;
  open_reports: number;
}

export interface AdminAccount {
  id: number;
  full_name: string;
  email: string;
  role: User["role"];
  active: boolean;
  registered_at: string;
  organisation: string | null;
  is_self: boolean;
}

export interface AdminBusiness {
  id: number;
  name: string;
  business_type: string;
  address: string;
  city: string;
  owner_id: number;
  owner_name: string;
  owner_email: string;
  active: boolean;
  registered_at: string;
  listings: number;
  open_listings: number;
  collected: number;
  open_reports: number;
}

export interface AdminListing {
  id: number;
  business_id: number;
  business_name: string;
  city: string;
  product_name: string;
  unit: Product["unit"];
  quantity: string;
  status: DonationStatus;
  created_at: string;
  pickup_from: string;
  pickup_until: string;
  notes: string | null;
  charity_name: string | null;
  overdue: boolean;
  open_reports: number;
  removable: boolean;
  history: Donation["history"];
}

export interface AdminReport {
  id: number;
  status: ReportStatus;
  reason: ReportReason;
  details: string;
  created_at: string;
  charity_name: string;
  resolution_note: string | null;
  resolved_at: string | null;
  listing_id: number;
  listing_status: DonationStatus;
  product_name: string;
  unit: Product["unit"];
  quantity: string;
  listing_notes: string | null;
  business_name: string;
  city: string;
  removable: boolean;
}

export interface SuggestedTimes {
  suggestions: { at: string; reason: string }[];
  note: string | null;
}

export interface SystemStatus {
  started_at: string;
  requests: number;
  by_status: Record<string, number>;
  median_ms: number | null;
  p95_ms: number | null;
  failing_routes: { route: string; failures: number }[];
  database_ms: number;
}
