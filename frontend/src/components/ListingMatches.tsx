import { useCallback } from "react";
import { donationApi } from "../api/endpoints";
import { formatDateTime } from "../format";
import { useResource } from "../hooks";
import type { Blocker } from "../types";
import { ErrorMessage } from "./ui";

const shopWording: Record<Blocker, string> = {
  city: "in another city",
  distance: "too far away",
  category: "do not accept this kind of food",
  storage: "cannot store it",
  hours: "cannot collect within your pickup window",
  booked: "are fully booked",
};

/** Ranked charities for one open listing, and why the others were left out. */
export default function ListingMatches({ listingId }: { listingId: number }) {
  const load = useCallback(() => donationApi.matches(listingId), [listingId]);
  const { data, error } = useResource(load);

  if (error) return <ErrorMessage message={error} />;
  if (!data) return <p className="p-2 text-sm text-stone-500">Looking for matches…</p>;

  const excluded = Object.entries(data.not_matched) as [Blocker, number][];

  return (
    <div className="space-y-3 bg-stone-50 p-3 text-sm">
      {data.matches.length === 0 && (
        <p className="font-medium">No registered charity can take this at the moment.</p>
      )}
      {data.matches.map((match, index) => (
        <div key={match.charity_id}>
          <p className="font-medium">
            {index + 1}. {match.charity_name}, {match.city}
            {match.distance_km != null && ` · ${match.distance_km.toFixed(1)} km`} · score{" "}
            {match.score} of 100
          </p>
          <p className="text-stone-600">{match.reasons.join(" · ")}</p>
          <p className="text-stone-600">
            Could first collect {formatDateTime(match.first_collection_from)} to{" "}
            {formatDateTime(match.first_collection_until)}
          </p>
          <p className="text-xs text-stone-500">
            {match.score_parts
              .map((part) => `${part.label} ${part.points}/${part.maximum}`)
              .join(" · ")}
          </p>
        </div>
      ))}
      {data.not_matched_count > 0 && (
        <p className="text-stone-500">
          {data.not_matched_count} not matched:{" "}
          {excluded.map(([blocker, count]) => `${count} ${shopWording[blocker]}`).join(", ")}. One
          charity can have more than one reason.
        </p>
      )}
    </div>
  );
}
