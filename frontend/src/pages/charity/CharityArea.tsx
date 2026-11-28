import { isAxiosError } from "axios";
import { NavLink, Navigate, Route, Routes } from "react-router";
import { charityApi } from "../../api/endpoints";
import { ErrorMessage } from "../../components/ui";
import { useResource } from "../../hooks";
import { navClass } from "../../navigation";
import AvailableDonationsPage from "./AvailableDonationsPage";
import CharityProfileForm from "./CharityProfileForm";
import ClaimsPage from "./ClaimsPage";

/** `null` means the organisation has not been registered yet. */
const loadCharity = () =>
  charityApi.mine().catch((error: unknown) => {
    if (isAxiosError(error) && error.response?.status === 404) return null;
    throw error;
  });

export default function CharityArea() {
  const charity = useResource(loadCharity);

  if (charity.error) return <ErrorMessage message={charity.error} />;
  if (charity.data === undefined) return <p className="text-stone-500">Loading…</p>;
  if (charity.data === null) return <CharityProfileForm onSaved={charity.reload} />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{charity.data.name}</h2>
        <nav className="flex flex-wrap gap-1">
          <NavLink to="/" end className={navClass}>
            Available
          </NavLink>
          <NavLink to="/collections" className={navClass}>
            My collections
          </NavLink>
          <NavLink to="/profile" className={navClass}>
            Profile
          </NavLink>
        </nav>
      </div>
      <Routes>
        <Route path="/" element={<AvailableDonationsPage />} />
        <Route path="/collections" element={<ClaimsPage />} />
        <Route
          path="/profile"
          element={<CharityProfileForm charity={charity.data} onSaved={charity.reload} />}
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
