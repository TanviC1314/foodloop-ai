import { Fragment, useState } from "react";
import { donationApi } from "../api/endpoints";
import ListingMatches from "../components/ListingMatches";
import { Button, Card, ErrorMessage, Table } from "../components/ui";
import { formatDateTime, formatQuantity, label } from "../format";
import { useAction, useResource } from "../hooks";
import type { Donation, DonationStatus } from "../types";

const badge: Record<DonationStatus, string> = {
  available: "bg-sky-100 text-sky-900",
  accepted: "bg-violet-100 text-violet-900",
  collection_scheduled: "bg-violet-100 text-violet-900",
  collected: "bg-emerald-100 text-emerald-800",
  completed: "bg-emerald-100 text-emerald-800",
  cancelled: "bg-stone-100 text-stone-600",
  expired: "bg-amber-100 text-amber-900",
};

export default function DonationsPage() {
  const donations = useResource(donationApi.list);
  const { run, busy, error } = useAction();
  const [open, setOpen] = useState<{ id: number; view: "history" | "matches" } | null>(null);
  const isOpen = (id: number, view: "history" | "matches") =>
    open?.id === id && open.view === view;
  const toggle = (id: number, view: "history" | "matches") =>
    setOpen(isOpen(id, view) ? null : { id, view });

  const cancel = (donation: Donation) => {
    const amount = `${formatQuantity(donation.quantity)} ${donation.unit}`;
    if (!window.confirm(`Cancel the listing and return ${amount} to stock?`)) return;
    void run(async () => {
      await donationApi.cancel(donation.id);
      await donations.reload();
    });
  };

  return (
    <Card title="Donation listings">
      <p className="mb-3 text-sm text-stone-600">
        Create a listing from a batch on the Stock or Surplus screen. Listed food is set aside until
        the listing is cancelled or its collection time passes.
      </p>
      <ErrorMessage message={error || donations.error} />
      {donations.data?.length === 0 && <p className="text-sm text-stone-500">No listings yet.</p>}
      {!!donations.data?.length && (
        <Table headings={["Product", "Quantity", "Collect by", "Status", ""]}>
          {donations.data.map((donation) => (
            <Fragment key={donation.id}>
              <tr>
                <td className="font-medium">{donation.product_name}</td>
                <td>
                  {formatQuantity(donation.quantity)} {donation.unit}
                </td>
                <td className="whitespace-nowrap">{formatDateTime(donation.pickup_until)}</td>
                <td>
                  <span className={`rounded-full px-2 py-0.5 text-xs ${badge[donation.status]}`}>
                    {label(donation.status)}
                  </span>
                </td>
                <td className="space-x-2 text-right whitespace-nowrap">
                  {donation.status === "available" && (
                    <Button
                      variant="secondary"
                      aria-expanded={isOpen(donation.id, "matches")}
                      onClick={() => toggle(donation.id, "matches")}
                    >
                      Matches
                    </Button>
                  )}
                  <Button
                    variant="secondary"
                    aria-expanded={isOpen(donation.id, "history")}
                    onClick={() => toggle(donation.id, "history")}
                  >
                    History
                  </Button>
                  {donation.status === "available" && (
                    <Button variant="danger" disabled={busy} onClick={() => cancel(donation)}>
                      Cancel
                    </Button>
                  )}
                </td>
              </tr>
              {isOpen(donation.id, "matches") && donation.status === "available" && (
                <tr>
                  <td colSpan={5}>
                    <ListingMatches listingId={donation.id} />
                  </td>
                </tr>
              )}
              {isOpen(donation.id, "history") && (
                <tr>
                  <td colSpan={5}>
                    <ul className="space-y-1 bg-stone-50 p-2 text-sm text-stone-600">
                      {donation.history.map((change) => (
                        <li key={change.created_at + change.to_status}>
                          {formatDateTime(change.created_at)} · {label(change.to_status)} ·{" "}
                          {change.changed_by ?? "Automatic"}
                          {change.note && ` · ${change.note}`}
                        </li>
                      ))}
                    </ul>
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </Table>
      )}
    </Card>
  );
}
