import { formatAmount, label } from "../format";
import type { ModelScore } from "../types";

const methods: Record<string, { name: string; how: string }> = {
  weekday_average: {
    name: "Same-weekday average",
    how: "Average of the last six of the same weekday.",
  },
  level_profile: {
    name: "Recent level and weekday pattern",
    how: "Sales over the last four weeks, shaped by how busy each weekday usually is.",
  },
  decaying_weekday_average: {
    name: "Weighted weekday average",
    how: "Like the weekday average, but older weeks count for less.",
  },
  blend: { name: "Blend", how: "The average of the three methods above." },
  moving_average: { name: "Four-week average", how: "The same figure every day." },
  seasonal_naive: { name: "Same day last week", how: "Repeats what sold a week ago." },
};

export const methodName = (model: string) => describe(model).name;

const describe = (model: string) => methods[model] ?? { name: label(model), how: "" };

const direction = (bias: number) =>
  Math.abs(bias) < 0.05
    ? "none"
    : `${bias > 0 ? "high" : "low"} by ${formatAmount(Math.abs(bias))}`;

/** Every method tried on this product's own sales, so the choice can be checked. */
export default function ModelComparison({ scores }: { scores: ModelScore[] }) {
  if (scores.length < 2) return null;
  const days = scores[0].observations;
  return (
    <details className="mt-2 text-sm">
      <summary className="cursor-pointer text-stone-600">How the methods compared</summary>
      <p className="mt-2 text-xs text-stone-500">
        Each method predicted {days} recent days of this product&apos;s sales from the days before
        them, so it never saw the answer. The one with the smallest error is used. With only weeks
        of sales the differences are small and can change with the next import.
      </p>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="text-stone-500">
            <tr>
              <th className="pr-3 pb-1 font-normal">Method</th>
              <th className="pr-3 pb-1 font-normal">Off by, per day</th>
              <th className="pb-1 font-normal">Leans</th>
            </tr>
          </thead>
          <tbody>
            {scores.map((score, index) => {
              const { name, how } = describe(score.model);
              return (
                <tr key={score.model} className="border-t border-stone-100 align-top">
                  <td className="py-1 pr-3">
                    <span className={index === 0 ? "font-medium" : ""}>{name}</span>
                    {index === 0 && (
                      <span className="ml-2 rounded-full bg-emerald-100 px-2 py-0.5 text-emerald-900">
                        Used
                      </span>
                    )}
                    {how && <span className="block text-stone-500">{how}</span>}
                  </td>
                  <td className="py-1 pr-3 whitespace-nowrap">{formatAmount(score.mae)}</td>
                  <td className="py-1 whitespace-nowrap">{direction(score.bias)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}
