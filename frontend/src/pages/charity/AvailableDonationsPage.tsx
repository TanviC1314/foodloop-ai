import { useNavigate } from "react-router";
import { donationApi } from "../../api/endpoints";
import LocationHint from "../../components/LocationHint";
import ReportListing from "../../components/ReportListing";
import { Button, Card, ErrorMessage } from "../../components/ui";
import { formatDateTime, formatUnit, label } from "../../format";
import { useAction, useResource } from "../../hooks";
import type { AvailableDonation, Blocker } from "../../types";

const charityWording: Record<Blocker, string> = {
  city: "in another city",
  distance: "further than you travel",
  category: "a kind of food you do not accept",
  storage: "needing storage you do not have",
  hours: "outside your collection hours",
  booked: "on days you are fully booked",
};

export default function AvailableDonationsPage({ located }: { located: boolean }) {
  const { data, error, reload } = useResource(donationApi.available);
  const excluded = Object.entries(data?.not_matched ?? {}) as [Blocker, number][];
  const action = useAction();
  const navigate = useNavigate();

  const accept = (donation: AvailableDonation) => {
    const what = `${formatUnit(donation.quantity, donation.unit)} of ${donation.product_name}`;
    if (!window.confirm(`Accept ${what}? The shop will expect you to collect it.`)) return;
    void action.run(async () => {
      try {
        await donationApi.accept(donation.id);
      } catch (cause) {
        // Someone else may have taken it: show the current list with the message.
        await reload();
        throw cause;
      }
      navigate("/collections");
    });
  };

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-stone-600">
          Open listings that fit your profile, most urgent first.
        </p>
        <Button variant="secondary" onClick={() => void reload()}>
          Refresh
        </Button>
      </div>
      {!located && <LocationHint />}
      <ErrorMessage message={action.error || error} />
      {data?.listings.length === 0 && (
        <p className="text-sm text-stone-500">Nothing that fits your profile right now.</p>
      )}
      {data?.listings.map((donation) => (
        <Card key={donation.id} title={donation.product_name}>
          <p className="text-sm font-medium">
            {formatUnit(donation.quantity, donation.unit)} from {donation.business_name},{" "}
            {donation.city}
            {donation.match.distance_km != null &&
              ` · ${donation.match.distance_km.toFixed(1)} km away`}
          </p>
          <p className="text-sm text-stone-600">
            {label(donation.category)} · {label(donation.storage)} · expires {donation.expiry_date}
          </p>
          <p className="text-sm text-stone-600">
            You could first collect {formatDateTime(donation.match.first_collection_from)} to{" "}
            {formatDateTime(donation.match.first_collection_until)}
          </p>
          {donation.notes && <p className="mt-1 text-sm">{donation.notes}</p>}
          <p className="mt-2 text-xs text-stone-500">
            Why you see this: {donation.match.reasons.join(" · ")}
          </p>
          <Button className="mt-3" disabled={action.busy} onClick={() => accept(donation)}>
            Accept
          </Button>
          <ReportListing listingId={donation.id} reported={donation.reported} />
        </Card>
      ))}
      {!!data?.not_matched_count && (
        <p className="text-sm text-stone-500">
          Open listings not shown: {data.not_matched_count} (
          {excluded.map(([blocker, count]) => `${count} ${charityWording[blocker]}`).join(", ")}).
          Check your profile if this looks wrong.
        </p>
      )}
    </div>
  );
}
