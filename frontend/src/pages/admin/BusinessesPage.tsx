import { useCallback, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { adminApi } from "../../api/endpoints";
import Pager, { PAGE_SIZE } from "../../components/Pager";
import { Button, Card, ErrorMessage, Input } from "../../components/ui";
import { label } from "../../format";
import { useResource } from "../../hooks";

export default function BusinessesPage() {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const load = useCallback(
    () => adminApi.businesses({ q: search || undefined, limit: PAGE_SIZE, offset }),
    [search, offset],
  );
  const { data, error } = useResource(load);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSearch(typed.trim());
    setOffset(0);
  };

  return (
    <div className="space-y-3">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1">
          <Input
            label="Business, city or owner's email"
            type="search"
            maxLength={120}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
          />
        </div>
        <Button type="submit" variant="secondary">
          Search
        </Button>
      </form>
      <ErrorMessage message={error} />
      {data?.total === 0 && <p className="text-sm text-stone-500">No businesses match.</p>}
      {data?.items.map((business) => (
        <Card key={business.id}>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="font-semibold">{business.name}</h3>
              <p className="text-sm text-stone-600">
                {label(business.business_type)} · {business.address}, {business.city}
              </p>
              <p className="text-sm break-all text-stone-600">
                {business.owner_name}, {business.owner_email}
              </p>
            </div>
            {!business.active && (
              <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-900">
                Suspended
              </span>
            )}
          </div>
          <p className="mt-2 text-sm">
            {business.listings} {business.listings === 1 ? "listing" : "listings"} ·{" "}
            {business.open_listings} open · {business.collected} collected
            {business.open_reports > 0 && (
              <span className="font-medium text-amber-900">
                {" "}
                · {business.open_reports} open {business.open_reports === 1 ? "report" : "reports"}
              </span>
            )}
          </p>
          <p className="mt-2 flex gap-4 text-sm">
            <Link className="text-emerald-800 underline" to={`/records?business=${business.id}`}>
              Donation records
            </Link>
            <Link
              className="text-emerald-800 underline"
              to={`/users?q=${encodeURIComponent(business.owner_email)}`}
            >
              Owner's account
            </Link>
          </p>
        </Card>
      ))}
      {data && <Pager offset={offset} total={data.total} onChange={setOffset} />}
    </div>
  );
}
