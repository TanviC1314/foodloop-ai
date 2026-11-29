import type { ReactNode } from "react";
import { Link } from "react-router";
import { dashboardApi } from "../api/endpoints";
import { AsTable, ColumnChart, RankedBarChart } from "../components/charts";
import { Card, ErrorMessage, Table } from "../components/ui";
import { formatDateTime, formatDay, formatMoney, formatTotals, formatUnit } from "../format";
import { useResource } from "../hooks";
import type { Dashboard } from "../types";

const BARS_SHOWN = 7;
const link = "text-emerald-800 underline";

function Tile({ title, value, children }: { title: string; value: string; children: ReactNode }) {
  return (
    <div className="rounded-lg border border-stone-200 bg-white p-4">
      <dt className="text-sm text-stone-600">{title}</dt>
      <dd className="mt-1 text-2xl font-semibold">{value}</dd>
      <dd className="mt-1 text-xs text-stone-500">{children}</dd>
    </div>
  );
}

function Tiles({ data }: { data: Dashboard }) {
  const { at_risk: risk, surplus, donations } = data;
  const rate = donations.acceptance_rate;
  return (
    <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <Tile title="Batches at risk" value={String(risk.expired + risk.expiring_soon)}>
        {risk.expired} expired · {risk.expiring_soon} expiring within 3 days
      </Tile>
      <Tile title="Predicted surplus" value={surplus ? formatTotals(surplus.totals) : "—"}>
        {surplus ? (
          <>
            Worth {formatMoney(surplus.total_value)} at your prices.{" "}
            <Link to="/surplus" className={link}>
              {surplus.outdated ? "Out of date: run again" : "See details"}
            </Link>
            {surplus.unknown_products > 0 &&
              ` · ${surplus.unknown_products} without enough history`}
          </>
        ) : (
          <Link to="/surplus" className={link}>
            Run a forecast
          </Link>
        )}
      </Tile>
      <Tile title="Active donations" value={String(donations.open + donations.held)}>
        {donations.open} waiting for a charity · {donations.held} accepted
        {donations.overdue > 0 && ` · ${donations.overdue} overdue`}
      </Tile>
      <Tile title="Completed donations" value={String(donations.completed)}>
        {donations.collected > 0 ? (
          <Link to="/donations" className={link}>
            {donations.collected} collected, waiting for you to complete
          </Link>
        ) : (
          "Confirmed by you after collection"
        )}
      </Tile>
      <Tile title="Food rescued" value={formatTotals(donations.rescued)}>
        Collected by charities, all time
      </Tile>
      <Tile
        title="Donation acceptance rate"
        value={rate === null ? "—" : `${Math.round(rate * 100)}%`}
      >
        {rate === null
          ? "No listing has had an outcome yet"
          : `${donations.accepted} accepted, ${donations.decided - donations.accepted} expired unclaimed`}
      </Tile>
    </dl>
  );
}

function CollectionsCard({ weeks }: { weeks: Dashboard["weekly_collections"] }) {
  const points = weeks.map((week) => ({
    name: formatDay(week.week_start),
    value: week.donations,
  }));
  return (
    <Card title="Donations collected per week">
      {points.every((point) => point.value === 0) ? (
        <p className="text-sm text-stone-500">No collections in the last {points.length} weeks.</p>
      ) : (
        <>
          <p className="mb-2 text-xs text-stone-500">Week starting Monday</p>
          <ColumnChart data={points} unit="Donations" />
          <AsTable
            headings={["Week starting", "Donations"]}
            rows={points.map((point) => [point.name, String(point.value)])}
          />
        </>
      )}
    </Card>
  );
}

function SurplusCard({ surplus }: { surplus: Dashboard["surplus"] }) {
  const products = surplus?.products ?? [];
  const bars = products.slice(0, BARS_SHOWN).map((p) => ({
    name: p.product_name,
    value: Number(p.value),
  }));
  const rest = products.slice(BARS_SHOWN);
  if (rest.length) {
    const value = rest.reduce((sum, p) => sum + Number(p.value), 0);
    bars.push({ name: `${rest.length} other products`, value });
  }

  return (
    <Card title="Predicted surplus by product">
      {!surplus && <p className="text-sm text-stone-500">No forecast yet.</p>}
      {surplus && !products.length && (
        <p className="text-sm text-stone-500">The latest forecast predicts no surplus.</p>
      )}
      {surplus && !!products.length && (
        <>
          <p className="mb-2 text-xs text-stone-500">
            Value at your selling prices, from the {surplus.horizon_days}-day forecast made{" "}
            {formatDateTime(surplus.forecast_at)}
          </p>
          <RankedBarChart data={bars} unit="Value" format={formatMoney} />
          <AsTable
            headings={["Product", "Predicted unsold", "Value"]}
            rows={products.map((p) => [
              p.product_name,
              formatUnit(p.quantity, p.unit),
              formatMoney(p.value),
            ])}
          />
        </>
      )}
    </Card>
  );
}

function RiskCard({ batches }: { batches: Dashboard["at_risk"]["batches"] }) {
  return (
    <Card title="Stock at risk">
      {!batches.length && (
        <p className="text-sm text-stone-500">Nothing is expired or expiring within 3 days.</p>
      )}
      {!!batches.length && (
        <>
          <Table headings={["Product", "Status", "Quantity", "Expires"]}>
            {batches.map((batch) => (
              <tr key={batch.batch_id}>
                <td className="font-medium">{batch.product_name}</td>
                <td className="whitespace-nowrap">
                  {/* Icon and words carry the meaning; colour only reinforces it. */}
                  {batch.expiry_status === "expired" ? (
                    <>
                      <span aria-hidden className="text-[#d03b3b]">
                        ✕
                      </span>{" "}
                      Expired
                    </>
                  ) : (
                    <>
                      <span aria-hidden className="text-[#b97d00]">
                        ▲
                      </span>{" "}
                      {batch.days_to_expiry === 0
                        ? "Expires today"
                        : `${batch.days_to_expiry} day${batch.days_to_expiry === 1 ? "" : "s"} left`}
                    </>
                  )}
                </td>
                <td>{formatUnit(batch.quantity, batch.unit)}</td>
                <td className="whitespace-nowrap">{batch.expiry_date}</td>
              </tr>
            ))}
          </Table>
          <p className="mt-2 text-sm">
            <Link to="/stock" className={link}>
              Manage stock
            </Link>
          </p>
        </>
      )}
    </Card>
  );
}

export default function DashboardPage() {
  const { data, error } = useResource(dashboardApi.get);

  if (error) return <ErrorMessage message={error} />;
  if (!data) return <p className="text-stone-500">Loading…</p>;

  return (
    <div className="space-y-4">
      <Tiles data={data} />
      <div className="grid gap-4 lg:grid-cols-2">
        <CollectionsCard weeks={data.weekly_collections} />
        <SurplusCard surplus={data.surplus} />
      </div>
      <RiskCard batches={data.at_risk.batches} />
    </div>
  );
}
