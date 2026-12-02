import { useCallback, useState, type ReactNode } from "react";
import { AsTable, RankedBarChart } from "../components/charts";
import { Card, ErrorMessage, Select, Table } from "../components/ui";
import { formatDay, formatMoney, formatTotals, formatUnit, label } from "../format";
import { useResource } from "../hooks";
import type { DonationAnalytics, OutcomeGroup } from "../types";

type Load = (days: number | null) => Promise<DonationAnalytics>;

const PERIODS = [
  { value: "30", text: "Last 30 days" },
  { value: "90", text: "Last 90 days" },
  { value: "365", text: "Last 12 months" },
  { value: "all", text: "All time" },
];
// Below this many settled listings a percentage says more than the data does.
const ENOUGH_FOR_A_RATE = 5;

const OUTCOMES: [keyof DonationAnalytics["outcomes"], string][] = [
  ["collected", "Collected"],
  ["unclaimed", "Nobody accepted"],
  ["fell_through", "Claim withdrawn"],
  ["cancelled", "Cancelled"],
  ["waiting", "Still open"],
  ["held", "Awaiting pickup"],
];

const collectedOf = ({ collected, settled }: { collected: number; settled: number }) => {
  if (settled === 0) return "—";
  const share =
    settled >= ENOUGH_FOR_A_RATE ? ` (${Math.round((collected / settled) * 100)}%)` : "";
  return `${collected} of ${settled}${share}`;
};

function formatHours(hours: number | null): string {
  if (hours === null) return "—";
  if (hours < 1) return `${Math.round(hours * 60)} min`;
  if (hours < 48) return `${Math.round(hours * 10) / 10} h`;
  return `${Math.round(hours / 24)} days`;
}

function Tile({ title, value, children }: { title: string; value: string; children: ReactNode }) {
  return (
    <div className="rounded-lg border border-stone-200 bg-white p-4">
      <dt className="text-sm text-stone-600">{title}</dt>
      <dd className="mt-1 text-2xl font-semibold">{value}</dd>
      <dd className="mt-1 text-xs text-stone-500">{children}</dd>
    </div>
  );
}

function Tiles({ data }: { data: DonationAnalytics }) {
  const { settled, collection_rate: rate, outcomes } = data;
  return (
    <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <Tile title="Listings" value={String(data.listed)}>
        {data.accepted} accepted by a charity at least once
      </Tile>
      <Tile
        title="Ended in collection"
        value={
          rate === null
            ? "—"
            : settled >= ENOUGH_FOR_A_RATE
              ? `${Math.round(rate * 100)}%`
              : `${outcomes.collected} of ${settled}`
        }
      >
        {rate === null
          ? "No listing has finished yet"
          : `Of ${settled} that were collected or expired. Cancelled and open ones are left out.`}
      </Tile>
      <Tile title="Typical wait for a charity" value={formatHours(data.median_hours_to_accept)}>
        Median time from listing to the first acceptance
      </Tile>
      <Tile title="Typical time to collect" value={formatHours(data.median_hours_to_collect)}>
        Median time from acceptance to collection
      </Tile>
      <Tile title="Food collected" value={formatTotals(data.rescued)}>
        {/* Across shops the prices may be in different currencies, so no total there. */}
        {data.by_product
          ? `Worth ${formatMoney(data.rescued_value)} at today's selling prices`
          : "Quantities in different units are listed separately"}
      </Tile>
      <Tile title="Claims withdrawn" value={String(data.withdrawals)}>
        Times a charity accepted and then gave a donation up
      </Tile>
    </dl>
  );
}

function OutcomesCard({ outcomes }: { outcomes: DonationAnalytics["outcomes"] }) {
  const points = OUTCOMES.map(([key, name]) => ({ name, value: outcomes[key] }));
  return (
    <Card title="What happened to the listings">
      <p className="mb-2 text-xs text-stone-500">Each listing is counted once.</p>
      <RankedBarChart data={points} unit="Listings" format={String} />
      <AsTable
        headings={["Outcome", "Listings"]}
        rows={points.map((point) => [point.name, String(point.value)])}
      />
    </Card>
  );
}

function GroupTable({
  title,
  note,
  heading,
  rows,
  name = (row) => row.name,
}: {
  title: string;
  note?: string;
  heading: string;
  rows: OutcomeGroup[];
  name?: (row: OutcomeGroup) => string;
}) {
  return (
    <Card title={title}>
      {note && <p className="mb-2 text-xs text-stone-500">{note}</p>}
      <Table headings={[heading, "Listed", "Collected"]}>
        {rows.map((row) => (
          <tr key={row.name}>
            <td>{name(row)}</td>
            <td className="tabular-nums">{row.listed}</td>
            <td className="whitespace-nowrap tabular-nums">{collectedOf(row)}</td>
          </tr>
        ))}
      </Table>
    </Card>
  );
}

function ProductsCard({ rows }: { rows: NonNullable<DonationAnalytics["by_product"]> }) {
  return (
    <Card title="By product">
      <Table headings={["Product", "Listed", "Collected", "Quantity collected"]}>
        {rows.map((row, index) => (
          <tr key={index}>
            <td className="font-medium">{row.name}</td>
            <td className="tabular-nums">{row.listed}</td>
            <td className="whitespace-nowrap tabular-nums">{collectedOf(row)}</td>
            <td className="whitespace-nowrap">{formatUnit(row.quantity_collected, row.unit)}</td>
          </tr>
        ))}
      </Table>
    </Card>
  );
}

function CharitiesCard({ rows }: { rows: DonationAnalytics["by_charity"] }) {
  return (
    <Card title="Charities">
      {!rows.length && (
        <p className="text-sm text-stone-500">No charity has taken a listing from this period.</p>
      )}
      {!!rows.length && (
        <Table headings={["Charity", "Collected", "Awaiting pickup", "Withdrawn"]}>
          {rows.map((row, index) => (
            <tr key={index}>
              <td className="font-medium">{row.name}</td>
              <td className="tabular-nums">{row.collected}</td>
              <td className="tabular-nums">{row.held}</td>
              <td className="tabular-nums">{row.withdrawn}</td>
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}

function Report({ load, days }: { load: Load; days: number | null }) {
  const fetcher = useCallback(() => load(days), [load, days]);
  const { data, error } = useResource(fetcher);

  if (error) return <ErrorMessage message={error} />;
  if (!data) return <p className="text-stone-500">Loading…</p>;

  const covers = data.since ? `since ${formatDay(data.since)}` : "so far";
  if (!data.listed) {
    return <p className="text-sm text-stone-500">No donations were listed {covers}.</p>;
  }
  return (
    <>
      <p className="text-sm text-stone-600">
        About the donations listed {covers}, whatever happened to them afterwards.
      </p>
      <Tiles data={data} />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <OutcomesCard outcomes={data.outcomes} />
        <GroupTable
          title="How long charities had"
          note="From listing to the end of the pickup window. A pattern here is a hint, not proof."
          heading="Time available"
          rows={data.by_window}
        />
        <GroupTable
          title="By category"
          heading="Category"
          rows={data.by_category}
          name={(row) => label(row.name)}
        />
        {data.by_city && <GroupTable title="By city" heading="Shop city" rows={data.by_city} />}
        <CharitiesCard rows={data.by_charity} />
      </div>
      {data.by_product && <ProductsCard rows={data.by_product} />}
    </>
  );
}

export default function AnalyticsPage({ load }: { load: Load }) {
  const [period, setPeriod] = useState("90");
  return (
    <div className="space-y-4">
      <div className="max-w-xs">
        <Select
          label="Period"
          value={period}
          options={PERIODS}
          onChange={(event) => setPeriod(event.target.value)}
        />
      </div>
      {/* Remounted on each change, so a slow earlier answer cannot overwrite a newer one. */}
      <Report key={period} load={load} days={period === "all" ? null : Number(period)} />
    </div>
  );
}
