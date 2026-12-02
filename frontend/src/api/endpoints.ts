import type {
  AdminCharity,
  AuditEntry,
  AvailableDonations,
  Charity,
  CharityInput,
  Claim,
  Dashboard,
  Donation,
  DonationAnalytics,
  DonationInput,
  Batch,
  BatchInput,
  Business,
  BusinessInput,
  ForecastRun,
  ImportReport,
  ImportSummary,
  ListingMatches,
  Movement,
  MovementInput,
  Notifications,
  Product,
  ProductInput,
  Role,
  Sale,
  Session,
  User,
} from "../types";
import { http } from "./client";

const data = <T>(response: { data: T }) => response.data;

export const authApi = {
  login: (email: string, password: string) =>
    http.post<Session>("/auth/login", { email, password }).then(data),
  register: (body: { email: string; password: string; full_name: string; role: Role }) =>
    http.post<Session>("/auth/register", body).then(data),
  me: () => http.get<User>("/auth/me").then(data),
};

export const businessApi = {
  mine: () => http.get<Business>("/businesses/me").then(data),
  create: (body: BusinessInput) => http.post<Business>("/businesses", body).then(data),
  update: (body: BusinessInput) => http.put<Business>("/businesses/me", body).then(data),
};

export const productApi = {
  list: () => http.get<Product[]>("/products").then(data),
  create: (body: ProductInput) => http.post<Product>("/products", body).then(data),
  update: (id: number, body: ProductInput) => http.put<Product>(`/products/${id}`, body).then(data),
  remove: (id: number) => http.delete(`/products/${id}`),
};

export const inventoryApi = {
  list: () => http.get<Batch[]>("/inventory").then(data),
  create: (body: BatchInput) => http.post<Batch>("/inventory", body).then(data),
  updateDates: (id: number, body: Pick<BatchInput, "received_date" | "expiry_date">) =>
    http.put<Batch>(`/inventory/${id}`, body).then(data),
  move: (id: number, body: MovementInput) =>
    http.post<Batch>(`/inventory/${id}/movements`, body).then(data),
  remove: (id: number) => http.delete(`/inventory/${id}`),
  movements: () => http.get<Movement[]>("/inventory/movements?limit=100").then(data),
};

export const salesApi = {
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    // Large files take longer than an ordinary request.
    return http.post<ImportReport>("/sales/imports", form, { timeout: 60_000 }).then(data);
  },
  imports: () => http.get<ImportSummary[]>("/sales/imports").then(data),
  report: (id: number) => http.get<ImportReport>(`/sales/imports/${id}`).then(data),
  recent: () => http.get<Sale[]>("/sales?limit=50").then(data),
};

export const forecastApi = {
  latest: () => http.get<ForecastRun>("/forecasts/latest").then(data),
  run: (horizon_days: number) =>
    http.post<ForecastRun>("/forecasts", { horizon_days }, { timeout: 60_000 }).then(data),
};

export const charityApi = {
  mine: () => http.get<Charity>("/charities/me").then(data),
  create: (body: CharityInput) => http.post<Charity>("/charities", body).then(data),
  update: (body: CharityInput) => http.put<Charity>("/charities/me", body).then(data),
};

export const donationApi = {
  list: () => http.get<Donation[]>("/donations").then(data),
  create: (body: DonationInput) => http.post<Donation>("/donations", body).then(data),
  cancel: (id: number, reason?: string) =>
    http.post<Donation>(`/donations/${id}/cancel`, { reason: reason ?? null }).then(data),
  markCollected: (id: number) => http.post<Donation>(`/donations/${id}/mark-collected`).then(data),
  complete: (id: number) => http.post<Donation>(`/donations/${id}/complete`).then(data),
  accept: (id: number) => http.post<Claim>(`/donations/${id}/accept`).then(data),
  available: () => http.get<AvailableDonations>("/donations/available").then(data),
  matches: (id: number) => http.get<ListingMatches>(`/donations/${id}/matches`).then(data),
};

export const claimApi = {
  list: () => http.get<Claim[]>("/claims").then(data),
  schedule: (id: number, scheduled_at: string, collector_name: string) =>
    http.post<Claim>(`/claims/${id}/schedule`, { scheduled_at, collector_name }).then(data),
  withdraw: (id: number) => http.post<Claim>(`/claims/${id}/withdraw`, {}).then(data),
  confirmCollection: (id: number) =>
    http.post<Claim>(`/claims/${id}/confirm-collection`).then(data),
};

/** `days` of null means all time. */
const period = (days: number | null) => ({ params: days === null ? {} : { days } });

export const analyticsApi = {
  mine: (days: number | null) =>
    http.get<DonationAnalytics>("/analytics/donations", period(days)).then(data),
  platform: (days: number | null) =>
    http.get<DonationAnalytics>("/admin/analytics/donations", period(days)).then(data),
};

export const dashboardApi = {
  get: () => http.get<Dashboard>("/dashboard").then(data),
};

export const stockImportApi = {
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return http.post<ImportReport>("/inventory/imports", form, { timeout: 60_000 }).then(data);
  },
  imports: () => http.get<ImportSummary[]>("/inventory/imports").then(data),
  report: (id: number) => http.get<ImportReport>(`/inventory/imports/${id}`).then(data),
};

export const notificationApi = {
  list: () => http.get<Notifications>("/notifications?limit=50").then(data),
  unreadCount: () => http.get<{ unread_count: number }>("/notifications/unread-count").then(data),
  read: (id: number) => http.post(`/notifications/${id}/read`),
  readAll: (up_to_id: number) => http.post("/notifications/read-all", { up_to_id }),
};

export const adminApi = {
  charities: (status: string) =>
    http
      .get<AdminCharity[]>("/admin/charities", { params: status === "all" ? {} : { status } })
      .then(data),
  verify: (id: number) => http.post<AdminCharity>(`/admin/charities/${id}/verify`).then(data),
  reject: (id: number, reason: string) =>
    http.post<AdminCharity>(`/admin/charities/${id}/reject`, { reason }).then(data),
  auditLog: () => http.get<AuditEntry[]>("/admin/audit-log").then(data),
};
