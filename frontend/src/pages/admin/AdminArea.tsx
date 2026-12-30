import { lazy, Suspense } from "react";
import { NavLink, Navigate, Route, Routes, useLocation } from "react-router";
import { adminApi, analyticsApi } from "../../api/endpoints";
import { useResource } from "../../hooks";
import { navClass } from "../../navigation";
import ActivityPage from "./ActivityPage";
import BusinessesPage from "./BusinessesPage";
import CharitiesPage from "./CharitiesPage";
import RecordsPage from "./RecordsPage";
import ReportsPage from "./ReportsPage";
import SystemPage from "./SystemPage";
import UsersPage from "./UsersPage";

// Loaded on demand, with the chart library.
const AnalyticsPage = lazy(() => import("../AnalyticsPage"));

/** How many things are waiting, beside the name of the screen where they wait. */
function Count({ value }: { value: number | undefined }) {
  if (!value) return null;
  return (
    <span className="ml-1.5 rounded-full bg-amber-600 px-1.5 py-0.5 text-xs font-semibold text-white">
      {value}
      <span className="sr-only"> waiting</span>
    </span>
  );
}

export default function AdminArea() {
  const summary = useResource(adminApi.summary);
  const { search } = useLocation();
  const recount = () => void summary.reload();

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Administration</h2>
        <nav className="flex flex-wrap gap-1">
          <NavLink to="/" end className={navClass}>
            Charities
            <Count value={summary.data?.pending_charities} />
          </NavLink>
          <NavLink to="/reports" className={navClass}>
            Reports
            <Count value={summary.data?.open_reports} />
          </NavLink>
          <NavLink to="/users" className={navClass}>
            Users
          </NavLink>
          <NavLink to="/businesses" className={navClass}>
            Businesses
          </NavLink>
          <NavLink to="/records" className={navClass}>
            Records
          </NavLink>
          <NavLink to="/analytics" className={navClass}>
            Analytics
          </NavLink>
          <NavLink to="/activity" className={navClass}>
            Activity
          </NavLink>
          <NavLink to="/system" className={navClass}>
            System
          </NavLink>
        </nav>
      </div>
      <Routes>
        <Route path="/" element={<CharitiesPage onChanged={recount} />} />
        <Route path="/reports" element={<ReportsPage onChanged={recount} />} />
        {/* The address can carry a filter, and a new one starts the screen again. */}
        <Route path="/users" element={<UsersPage key={search} />} />
        <Route path="/businesses" element={<BusinessesPage />} />
        <Route path="/records" element={<RecordsPage />} />
        <Route
          path="/analytics"
          element={
            <Suspense fallback={<p className="text-stone-500">Loading…</p>}>
              <AnalyticsPage load={analyticsApi.platform} />
            </Suspense>
          }
        />
        <Route path="/activity" element={<ActivityPage />} />
        <Route path="/system" element={<SystemPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
