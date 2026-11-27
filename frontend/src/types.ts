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
  movement_type: "received" | "waste" | "adjustment" | "removal";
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
}

export interface Sale {
  id: number;
  product_id: number;
  product_name: string;
  sale_date: string;
  quantity: string;
  unit_price: string | null;
}
