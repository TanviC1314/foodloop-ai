import { isAxiosError } from "axios";
import { lazy, Suspense } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router";
import { businessApi } from "./api/endpoints";
import { useAuth } from "./auth/AuthContext";
import { Button, ErrorMessage } from "./components/ui";
import { useResource } from "./hooks";
import { navClass } from "./navigation";
import AuthPage from "./pages/AuthPage";
import BusinessSetupPage from "./pages/BusinessSetupPage";
import CharityArea from "./pages/charity/CharityArea";
import DonationsPage from "./pages/DonationsPage";
import HistoryPage from "./pages/HistoryPage";
import ProductsPage from "./pages/ProductsPage";
import SalesPage from "./pages/SalesPage";
import StockPage from "./pages/StockPage";
import SurplusPage from "./pages/SurplusPage";
import type { User } from "./types";

// Loaded on demand: the chart library is large and only the dashboard needs it.
const DashboardPage = lazy(() => import("./pages/DashboardPage"));

/** `null` means the owner has not registered a business yet. */
const loadBusiness = () =>
  businessApi.mine().catch((error: unknown) => {
    if (isAxiosError(error) && error.response?.status === 404) return null;
    throw error;
  });

function OwnerArea() {
  const business = useResource(loadBusiness);

  if (business.error) return <ErrorMessage message={business.error} />;
  if (business.data === undefined) return <p className="text-stone-500">Loading…</p>;
  if (business.data === null) return <BusinessSetupPage onCreated={business.reload} />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{business.data.name}</h2>
        <nav className="flex flex-wrap gap-1">
          <NavLink to="/" end className={navClass}>
            Dashboard
          </NavLink>
          <NavLink to="/stock" className={navClass}>
            Stock
          </NavLink>
          <NavLink to="/surplus" className={navClass}>
            Surplus
          </NavLink>
          <NavLink to="/donations" className={navClass}>
            Donations
          </NavLink>
          <NavLink to="/products" className={navClass}>
            Products
          </NavLink>
          <NavLink to="/sales" className={navClass}>
            Sales
          </NavLink>
          <NavLink to="/history" className={navClass}>
            History
          </NavLink>
        </nav>
      </div>
      <Routes>
        <Route
          path="/"
          element={
            <Suspense fallback={<p className="text-stone-500">Loading…</p>}>
              <DashboardPage />
            </Suspense>
          }
        />
        <Route path="/stock" element={<StockPage />} />
        <Route path="/surplus" element={<SurplusPage />} />
        <Route path="/donations" element={<DonationsPage />} />
        <Route path="/products" element={<ProductsPage />} />
        <Route path="/sales" element={<SalesPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}

function SignedIn({ user }: { user: User }) {
  const { signOut } = useAuth();
  return (
    <div className="mx-auto max-w-5xl space-y-4 p-4">
      <header className="flex items-center justify-between border-b border-stone-200 pb-3">
        <h1 className="text-xl font-bold text-emerald-800">FoodLoop AI</h1>
        <div className="flex items-center gap-3 text-sm">
          <span className="text-stone-600">{user.full_name}</span>
          <Button variant="secondary" onClick={signOut}>
            Sign out
          </Button>
        </div>
      </header>
      {user.role === "owner" && <OwnerArea />}
      {user.role === "charity" && <CharityArea />}
      {user.role === "admin" && (
        <p className="text-sm text-stone-600">Admin screens have not been built yet.</p>
      )}
    </div>
  );
}

export default function App() {
  const { user } = useAuth();
  return user ? <SignedIn key={user.id} user={user} /> : <AuthPage />;
}
