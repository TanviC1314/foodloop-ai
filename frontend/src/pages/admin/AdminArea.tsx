import { lazy, Suspense } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router";
import { analyticsApi } from "../../api/endpoints";
import { navClass } from "../../navigation";
import ActivityPage from "./ActivityPage";
import CharitiesPage from "./CharitiesPage";

// Loaded on demand, with the chart library.
const AnalyticsPage = lazy(() => import("../AnalyticsPage"));

export default function AdminArea() {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Administration</h2>
        <nav className="flex flex-wrap gap-1">
          <NavLink to="/" end className={navClass}>
            Charities
          </NavLink>
          <NavLink to="/donations" className={navClass}>
            Donations
          </NavLink>
          <NavLink to="/activity" className={navClass}>
            Activity
          </NavLink>
        </nav>
      </div>
      <Routes>
        <Route path="/" element={<CharitiesPage />} />
        <Route
          path="/donations"
          element={
            <Suspense fallback={<p className="text-stone-500">Loading…</p>}>
              <AnalyticsPage load={analyticsApi.platform} />
            </Suspense>
          }
        />
        <Route path="/activity" element={<ActivityPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
