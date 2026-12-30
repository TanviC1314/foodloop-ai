import { useState, type FormEvent } from "react";
import { claimApi } from "../api/endpoints";
import { formatDateTime, formatUnit, label, toLocalInput } from "../format";
import { useAction } from "../hooks";
import type { Claim } from "../types";
import { StatusBadge } from "./DonationRow";
import ReportListing from "./ReportListing";
import SuggestedTimes from "./SuggestedTimes";
import { Button, Card, ErrorMessage, Input } from "./ui";

/** The earliest sensible time to suggest: the booked one, else the first possible. */
function suggestedTime(claim: Claim): string {
  const suggestion = claim.scheduled_at ?? claim.first_collection_from;
  if (!suggestion) return "";
  return toLocalInput(new Date(Math.max(new Date(suggestion).getTime(), Date.now())));
}

/** A donation this charity holds or held, with the next step it can take. */
export default function ClaimCard({
  claim,
  onChanged,
}: {
  claim: Claim;
  onChanged: () => Promise<void>;
}) {
  const { run, busy, error } = useAction();
  const [when, setWhen] = useState(() => suggestedTime(claim));
  const [collector, setCollector] = useState(claim.collector_name ?? "");
  const { status } = claim;
  const open = status === "accepted" || status === "collection_scheduled";

  const apply = (action: () => Promise<unknown>) =>
    void run(async () => {
      await action();
      await onChanged();
    });

  const book = (event: FormEvent) => {
    event.preventDefault();
    apply(() => claimApi.schedule(claim.id, new Date(when).toISOString(), collector));
  };

  const withdraw = () => {
    if (window.confirm(`Give up ${claim.product_name} from ${claim.business_name}?`)) {
      apply(() => claimApi.withdraw(claim.id));
    }
  };

  return (
    <Card title={claim.product_name}>
      <p className="text-sm font-medium">
        {formatUnit(claim.quantity, claim.unit)} from {claim.business_name}, {claim.city}{" "}
        {status ? (
          <StatusBadge status={status} />
        ) : (
          <span className="rounded-full bg-stone-100 px-2 py-0.5 text-xs text-stone-600">
            {claim.request_status === "withdrawn" ? "You gave this up" : "Cancelled"}
          </span>
        )}
      </p>
      {claim.closing_note && <p className="text-sm text-stone-600">Reason: {claim.closing_note}</p>}

      {claim.address && (
        <div className="text-sm text-stone-600">
          <p>
            {claim.address}, {claim.city} · {label(claim.storage)} · expires {claim.expiry_date}
          </p>
          <p>
            Pickup window {formatDateTime(claim.pickup_from)} to{" "}
            {formatDateTime(claim.pickup_until)}
          </p>
          {status === "collection_scheduled" && claim.scheduled_at && (
            <p>
              You are collecting {formatDateTime(claim.scheduled_at)} ({claim.collector_name})
            </p>
          )}
          {claim.notes && <p className="text-stone-900">{claim.notes}</p>}
        </div>
      )}
      {claim.overdue && (
        <p className="mt-1 text-sm text-amber-900">
          The pickup window has ended. Confirm the collection if you made it, or give this up.
        </p>
      )}

      {open && !claim.overdue && (
        <SuggestedTimes listingId={claim.id} chosen={when} onChoose={setWhen} />
      )}
      {open && !claim.overdue && (
        <form onSubmit={book} className="mt-3 grid items-end gap-3 sm:grid-cols-3">
          <Input
            label="Collection time"
            type="datetime-local"
            required
            value={when}
            onChange={(e) => setWhen(e.target.value)}
          />
          <Input
            label="Who is collecting"
            required
            maxLength={120}
            value={collector}
            onChange={(e) => setCollector(e.target.value)}
          />
          <Button
            type="submit"
            variant={status === "accepted" ? "primary" : "secondary"}
            disabled={busy}
          >
            {status === "accepted" ? "Schedule collection" : "Change time"}
          </Button>
        </form>
      )}
      <div className="mt-3 flex gap-2">
        {status === "collection_scheduled" && (
          <Button disabled={busy} onClick={() => apply(() => claimApi.confirmCollection(claim.id))}>
            Confirm collection
          </Button>
        )}
        {open && (
          <Button variant="danger" disabled={busy} onClick={withdraw}>
            Give up
          </Button>
        )}
      </div>
      <div className="mt-2">
        <ErrorMessage message={error} />
      </div>
      <ReportListing listingId={claim.id} reported={claim.reported} />
    </Card>
  );
}
