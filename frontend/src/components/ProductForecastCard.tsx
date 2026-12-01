import { Fragment, useState } from "react";
import { Link } from "react-router";
import { formatAmount, formatUnit } from "../format";
import type { Action, ProductForecast } from "../types";
import DonationForm from "./DonationForm";
import ModelComparison, { methodName } from "./ModelComparison";
import { Button, Card, Table } from "./ui";

const actions: Record<Action, { text: string; style: string }> = {
  donate: { text: "Donate", style: "bg-sky-100 text-sky-900" },
  markdown: { text: "Mark down", style: "bg-amber-100 text-amber-900" },
  remove: { text: "Remove", style: "bg-red-100 text-red-800" },
  review: { text: "Check", style: "bg-violet-100 text-violet-900" },
  none: { text: "No action", style: "bg-stone-100 text-stone-600" },
};

function Figure({ title, value }: { title: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-stone-500">{title}</dt>
      <dd className="text-lg font-semibold">{value}</dd>
    </div>
  );
}

export default function ProductForecastCard({ forecast }: { forecast: ProductForecast }) {
  const [offering, setOffering] = useState<number | null>(null);
  const [listed, setListed] = useState<number[]>([]);
  const amount = (value: string | null) =>
    value === null ? "Unknown" : formatUnit(Math.round(Number(value) * 10) / 10, forecast.unit);

  return (
    <Card title={forecast.product_name}>
      <dl className="grid grid-cols-3 gap-3">
        <Figure title="Expected demand" value={amount(forecast.predicted_demand)} />
        <Figure title="In stock" value={amount(forecast.stock_quantity)} />
        <Figure title="Likely unsold at expiry" value={amount(forecast.predicted_surplus)} />
      </dl>

      {forecast.model_name && (
        <p className="mt-2 text-xs text-stone-500">
          Method: {methodName(forecast.model_name).toLowerCase()}, from {forecast.history_days} days
          of sales.
          {forecast.mae !== null &&
            ` In recent tests it was off by ${formatAmount(forecast.mae)} per day on average.`}
        </p>
      )}
      <ModelComparison scores={forecast.model_scores} />
      {forecast.notes.length > 0 && (
        <ul className="mt-2 list-disc pl-5 text-sm text-amber-900">
          {forecast.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}

      {forecast.batches.length > 0 && (
        <div className="mt-3">
          <Table headings={["Expires", "Quantity", "Unsold", "Action", "Why", ""]}>
            {forecast.batches.map((batch) => (
              <Fragment key={batch.batch_id}>
                <tr>
                  <td className="whitespace-nowrap">{batch.expiry_date}</td>
                  <td>{formatAmount(batch.quantity)}</td>
                  <td>
                    {batch.predicted_surplus === null ? "—" : formatAmount(batch.predicted_surplus)}
                  </td>
                  <td>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs whitespace-nowrap ${actions[batch.action].style}`}
                    >
                      {actions[batch.action].text}
                    </span>
                  </td>
                  <td className="text-stone-600">{batch.reason}</td>
                  <td className="text-right whitespace-nowrap">
                    {listed.includes(batch.batch_id) ? (
                      <Link to="/donations" className="text-emerald-800 underline">
                        Listed
                      </Link>
                    ) : (
                      batch.action === "donate" &&
                      Number(batch.predicted_surplus) > 0 && (
                        <Button variant="secondary" onClick={() => setOffering(batch.batch_id)}>
                          Offer
                        </Button>
                      )
                    )}
                  </td>
                </tr>
                {offering === batch.batch_id && (
                  <tr>
                    <td colSpan={6}>
                      <DonationForm
                        batchId={batch.batch_id}
                        productName={forecast.product_name}
                        unit={forecast.unit}
                        expiryDate={batch.expiry_date}
                        defaultQuantity={batch.predicted_surplus ?? batch.quantity}
                        onCreated={() => {
                          setListed([...listed, batch.batch_id]);
                          setOffering(null);
                        }}
                        onCancel={() => setOffering(null)}
                      />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </Table>
        </div>
      )}
    </Card>
  );
}
