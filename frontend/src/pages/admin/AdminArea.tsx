import { NavLink, Navigate, Route, Routes } from "react-router";
import { navClass } from "../../navigation";
import ActivityPage from "./ActivityPage";
import CharitiesPage from "./CharitiesPage";

export default function AdminArea() {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Administration</h2>
        <nav className="flex flex-wrap gap-1">
          <NavLink to="/" end className={navClass}>
            Charities
          </NavLink>
          <NavLink to="/activity" className={navClass}>
            Activity
          </NavLink>
        </nav>
      </div>
      <Routes>
        <Route path="/" element={<CharitiesPage />} />
        <Route path="/activity" element={<ActivityPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
