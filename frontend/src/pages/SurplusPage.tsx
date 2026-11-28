import { isAxiosError } from "axios";
import { useState, type FormEvent } from "react";
import { forecastApi } from "../api/endpoints";
import ProductForecastCard from "../components/ProductForecastCard";
import { Button, Card, ErrorMessage, Select } from "../components/ui";
import { useAction, useResource } from "../hooks";

const PERIODS = [
  { value: "1", text: "Today" },
  { value: "3", text: "Next 3 days" },
  { value: "7", text: "Next 7 days" },
  { value: "14", text: "Next 14 days" },
];

/** `null` means no forecast has been run yet. */
const loadLatest = () =>
  forecastApi.latest().catch((error: unknown) => {
    if (isAxiosError(error) && error.response?.status === 404) return null;
    throw error;
  });

export default function SurplusPage() {
  const latest = useResource(loadLatest);
  const { run, busy, error } = useAction();
  const [horizon, setHorizon] = useState("7");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await forecastApi.run(Number(horizon));
      await latest.reload();
    });
  };

  const forecast = latest.data;

  return (
    <div className="space-y-4">
      <Card title="Predict surplus">
        <p className="mb-3 text-sm text-stone-600">
          Estimates what you are likely to sell from your sales history, then checks it against the
          stock and expiry dates you have recorded. Update your stock first. These are estimates:
          use your own judgement, especially about food safety.
        </p>
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <Select
            label="Period"
            options={PERIODS}
            value={horizon}
            onChange={(e) => setHorizon(e.target.value)}
          />
          <Button type="submit" disabled={busy}>
            {busy ? "Working…" : "Run forecast"}
          </Button>
        </form>
        <div className="mt-3">
          <ErrorMessage message={error || latest.error} />
        </div>
      </Card>

      {forecast === null && <p className="text-sm text-stone-500">No forecast yet.</p>}
      {forecast && (
        <>
          <p className="text-sm text-stone-600">
            Made {new Date(forecast.created_at).toLocaleString()} for{" "}
            {forecast.horizon_days === 1 ? "that day" : `${forecast.horizon_days} days`}. Run it
            again after stock or sales change.
          </p>
          {forecast.products.length === 0 && (
            <p className="text-sm text-stone-500">Add stock or import sales first.</p>
          )}
          {forecast.products.map((product) => (
            <ProductForecastCard key={`${forecast.id}-${product.product_id}`} forecast={product} />
          ))}
        </>
      )}
    </div>
  );
}
