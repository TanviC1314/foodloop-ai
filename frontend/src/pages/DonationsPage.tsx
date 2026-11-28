import { donationApi } from "../api/endpoints";
import DonationRow from "../components/DonationRow";
import { Button, Card, ErrorMessage } from "../components/ui";
import { useResource } from "../hooks";

export default function DonationsPage() {
  const donations = useResource(donationApi.list);

  return (
    <Card title="Donation listings">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-stone-600">
          Create a listing from a batch on the Stock or Surplus screen. Listed food is set aside
          until it is collected, cancelled, or its collection time passes with nobody taking it.
        </p>
        <Button variant="secondary" onClick={() => void donations.reload()}>
          Refresh
        </Button>
      </div>
      <ErrorMessage message={donations.error} />
      {donations.data?.length === 0 && <p className="text-sm text-stone-500">No listings yet.</p>}
      <ul className="divide-y divide-stone-100">
        {donations.data?.map((donation) => (
          <DonationRow key={donation.id} donation={donation} onChanged={donations.reload} />
        ))}
      </ul>
    </Card>
  );
}
