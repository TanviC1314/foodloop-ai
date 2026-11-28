import { donationApi } from "../../api/endpoints";
import { Button, Card, ErrorMessage } from "../../components/ui";
import { formatDateTime, formatQuantity, label } from "../../format";
import { useResource } from "../../hooks";

export default function AvailableDonationsPage() {
  const donations = useResource(donationApi.available);

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-stone-600">
          All open listings, most urgent first. They are not yet filtered to what you can take, and
          accepting a donation is not possible yet.
        </p>
        <Button variant="secondary" onClick={() => void donations.reload()}>
          Refresh
        </Button>
      </div>
      <ErrorMessage message={donations.error} />
      {donations.data?.length === 0 && (
        <p className="text-sm text-stone-500">Nothing is available right now.</p>
      )}
      {donations.data?.map((donation) => (
        <Card key={donation.id} title={donation.product_name}>
          <p className="text-sm font-medium">
            {formatQuantity(donation.quantity)} {donation.unit} from {donation.business_name},{" "}
            {donation.city}
          </p>
          <p className="text-sm text-stone-600">
            {label(donation.category)} · {label(donation.storage)} · expires {donation.expiry_date}
          </p>
          <p className="text-sm text-stone-600">
            Collect {formatDateTime(donation.pickup_from)} to{" "}
            {formatDateTime(donation.pickup_until)}
          </p>
          {donation.notes && <p className="mt-1 text-sm">{donation.notes}</p>}
        </Card>
      ))}
    </div>
  );
}
