import { useCallback } from "react";
import { claimApi } from "../api/endpoints";
import { formatDateTime, toLocalInput } from "../format";
import { useResource } from "../hooks";

/** Times worth considering. Choosing one only fills in the form: nothing is booked. */
export default function SuggestedTimes({
  listingId,
  chosen,
  onChoose,
}: {
  listingId: number;
  chosen: string;
  onChoose: (value: string) => void;
}) {
  const load = useCallback(() => claimApi.suggestedTimes(listingId), [listingId]);
  const { data } = useResource(load);

  // Advice is optional: if it cannot be fetched, the form below still works.
  if (!data) return null;
  if (data.note) return <p className="mt-3 text-sm text-stone-600">{data.note}.</p>;

  return (
    <div className="mt-3">
      <p className="text-sm font-medium text-stone-700">Suggested times</p>
      <ul className="mt-1 space-y-1">
        {data.suggestions.map((suggestion) => {
          const value = toLocalInput(new Date(suggestion.at));
          return (
            <li key={suggestion.at} className="flex flex-wrap items-center gap-x-2 text-sm">
              <button
                type="button"
                aria-pressed={chosen === value}
                className={`rounded-md border px-2 py-1 ${
                  chosen === value
                    ? "border-emerald-700 bg-emerald-50 text-emerald-900"
                    : "border-stone-300 bg-white hover:bg-stone-100"
                }`}
                onClick={() => onChoose(value)}
              >
                {formatDateTime(suggestion.at)}
              </button>
              <span className="text-stone-600">{suggestion.reason}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
