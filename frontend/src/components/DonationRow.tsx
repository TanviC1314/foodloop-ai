import { useState, type FormEvent } from "react";
import { donationApi } from "../api/endpoints";
import { formatDateTime, formatQuantity, label } from "../format";
import { useAction } from "../hooks";
import type { Donation, DonationStatus } from "../types";
import ListingMatches from "./ListingMatches";
import { Button, ErrorMessage, Input } from "./ui";

export const statusStyle: Record<DonationStatus, string> = {
  available: "bg-sky-100 text-sky-900",
  accepted: "bg-violet-100 text-violet-900",
  collection_scheduled: "bg-violet-100 text-violet-900",
  collected: "bg-emerald-100 text-emerald-800",
  completed: "bg-emerald-100 text-emerald-800",
  cancelled: "bg-stone-100 text-stone-600",
  expired: "bg-amber-100 text-amber-900",
};

export function StatusBadge({ status }: { status: DonationStatus }) {
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs whitespace-nowrap ${statusStyle[status]}`}>
      {label(status)}
    </span>
  );
}

function collectionText({ status, collection }: Donation): string {
  if (status === "collected" || status === "completed") {
    return `Collected by ${collection?.collector_name}.`;
  }
  if (!collection?.scheduled_at) return "No collection time yet.";
  return `Collecting ${formatDateTime(collection.scheduled_at)} (${collection.collector_name}).`;
}

type Panel = "matches" | "history" | "cancel";

/** One of the shop's listings, with everything the shop can do to it. */
export default function DonationRow({
  donation,
  onChanged,
}: {
  donation: Donation;
  onChanged: () => Promise<void>;
}) {
  const { run, busy, error } = useAction();
  const [panel, setPanel] = useState<Panel | null>(null);
  const [reason, setReason] = useState("");
  const { status, collection } = donation;
  const cancellable = ["available", "accepted", "collection_scheduled"].includes(status);
  const amount = `${formatQuantity(donation.quantity)} ${donation.unit}`;

  const toggle = (next: Panel) => setPanel(panel === next ? null : next);

  const apply = (action: () => Promise<unknown>) =>
    void run(async () => {
      await action();
      setPanel(null);
      await onChanged();
    });

  const startCancel = () => {
    if (collection) toggle("cancel");
    else if (window.confirm(`Cancel the listing and return ${amount} to stock?`)) {
      apply(() => donationApi.cancel(donation.id));
    }
  };

  const confirmCancel = (event: FormEvent) => {
    event.preventDefault();
    apply(() => donationApi.cancel(donation.id, reason));
  };

  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium">
            {donation.product_name} · {amount} <StatusBadge status={status} />
          </p>
          <p className="text-sm text-stone-600">
            Collect by {formatDateTime(donation.pickup_until)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {status === "collection_scheduled" && (
            <Button
              disabled={busy}
              onClick={() => apply(() => donationApi.markCollected(donation.id))}
            >
              Mark collected
            </Button>
          )}
          {status === "collected" && (
            <Button disabled={busy} onClick={() => apply(() => donationApi.complete(donation.id))}>
              Complete
            </Button>
          )}
          {status === "available" && (
            <Button variant="secondary" onClick={() => toggle("matches")}>
              Matches
            </Button>
          )}
          <Button variant="secondary" onClick={() => toggle("history")}>
            History
          </Button>
          {cancellable && (
            <Button variant="danger" disabled={busy} onClick={startCancel}>
              Cancel
            </Button>
          )}
        </div>
      </div>

      {collection && (
        <p className="text-sm">
          {collection.charity_name}, {collection.address}, {collection.city}.{" "}
          {collectionText(donation)}
        </p>
      )}
      {donation.overdue && (
        <p className="text-sm text-amber-900">
          The pickup window has ended without a confirmed collection. Mark it collected if the food
          has gone, or cancel to return it to stock.
        </p>
      )}
      <ErrorMessage message={error} />

      {panel === "cancel" && collection && (
        <form onSubmit={confirmCancel} className="flex flex-wrap items-end gap-2">
          <Input
            label={`Why? ${collection.charity_name} will see this.`}
            required
            maxLength={255}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <Button type="submit" variant="danger" disabled={busy}>
            Cancel listing
          </Button>
        </form>
      )}
      {panel === "matches" && status === "available" && <ListingMatches listingId={donation.id} />}
      {panel === "history" && (
        <ul className="space-y-1 bg-stone-50 p-2 text-sm text-stone-600">
          {donation.history.map((change, index) => (
            <li key={index}>
              {formatDateTime(change.created_at)} · {label(change.to_status)} ·{" "}
              {change.changed_by ?? "Automatic"}
              {change.note && ` · ${change.note}`}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}
