import { isAxiosError } from "axios";
import { NavLink, Navigate, Route, Routes } from "react-router";
import { charityApi } from "../../api/endpoints";
import NotificationsLink from "../../components/NotificationsLink";
import { ErrorMessage } from "../../components/ui";
import { useResource } from "../../hooks";
import { navClass } from "../../navigation";
import { useUnreadCount } from "../../notifications";
import type { AppNotification } from "../../types";
import NotificationsPage from "../NotificationsPage";
import AvailableDonationsPage from "./AvailableDonationsPage";
import CharityProfileForm from "./CharityProfileForm";
import ClaimsPage from "./ClaimsPage";
import VerificationNotice from "./VerificationNotice";

/** `null` means the organisation has not been registered yet. */
const loadCharity = () =>
  charityApi.mine().catch((error: unknown) => {
    if (isAxiosError(error) && error.response?.status === 404) return null;
    throw error;
  });

function destination({ type }: AppNotification) {
  if (type === "new_match") return { to: "/", text: "See available" };
  if (type === "report_decided") return { to: "/", text: "See available" };
  if (type === "charity_verified") return { to: "/", text: "See available" };
  if (type === "charity_rejected") return { to: "/profile", text: "Open my profile" };
  return { to: "/collections", text: "Open my collections" };
}

export default function CharityArea() {
  const charity = useResource(loadCharity);
  const unread = useUnreadCount();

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
          <NotificationsLink unread={unread.count} />
        </nav>
      </div>
      <VerificationNotice charity={charity.data} />
      <Routes>
        <Route
          path="/"
          element={
            charity.data.verification_status === "verified" ? (
              <AvailableDonationsPage located={charity.data.latitude != null} />
            ) : (
              <p className="text-sm text-stone-500">
                Donations that fit your profile will appear here once you are verified.
              </p>
            )
          }
        />
        <Route path="/collections" element={<ClaimsPage />} />
        <Route
          path="/notifications"
          element={
            <NotificationsPage
              unread={unread.count}
              onRead={unread.refresh}
              destination={destination}
            />
          }
        />
        <Route
          path="/profile"
          element={<CharityProfileForm charity={charity.data} onSaved={charity.reload} />}
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
