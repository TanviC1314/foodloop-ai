import { donationApi } from "../../api/endpoints";
import { Button, Card, ErrorMessage } from "../../components/ui";
import { formatDateTime, formatQuantity, label } from "../../format";
import { useResource } from "../../hooks";
import type { Blocker } from "../../types";

const charityWording: Record<Blocker, string> = {
  city: "in another city",
  category: "a kind of food you do not accept",
  storage: "needing storage you do not have",
  hours: "outside your collection hours",
};

export default function AvailableDonationsPage() {
  const { data, error, reload } = useResource(donationApi.available);
  const excluded = Object.entries(data?.not_matched ?? {}) as [Blocker, number][];

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-stone-600">
          Open listings that fit your profile, most urgent first. Accepting a donation is not
          possible yet.
        </p>
        <Button variant="secondary" onClick={() => void reload()}>
          Refresh
        </Button>
      </div>
      <ErrorMessage message={error} />
      {data?.listings.length === 0 && (
        <p className="text-sm text-stone-500">Nothing that fits your profile right now.</p>
      )}
      {data?.listings.map((donation) => (
        <Card key={donation.id} title={donation.product_name}>
          <p className="text-sm font-medium">
            {formatQuantity(donation.quantity)} {donation.unit} from {donation.business_name},{" "}
            {donation.city}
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
