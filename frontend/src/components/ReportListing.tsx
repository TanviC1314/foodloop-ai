import { useState, type FormEvent } from "react";
import { donationApi } from "../api/endpoints";
import { useAction } from "../hooks";
import type { ReportReason } from "../types";
import { Button, ErrorMessage, Input, Select } from "./ui";

export const REPORT_REASONS: { value: ReportReason; text: string }[] = [
  { value: "food_safety", text: "Food safety concern" },
  { value: "inaccurate", text: "Not as described" },
  { value: "unavailable", text: "Not there to collect" },
  { value: "other", text: "Something else" },
];

/** A charity's way of telling an administrator that something is wrong with a listing. */
export default function ReportListing({
  listingId,
  reported,
}: {
  listingId: number;
  reported: boolean;
}) {
  const { run, busy, error } = useAction();
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);
  const [reason, setReason] = useState<ReportReason>("food_safety");
  const [details, setDetails] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await donationApi.report(listingId, reason, details);
      setSent(true);
    });
  };

  if (reported || sent) {
    return <p className="mt-2 text-xs text-stone-500">You have reported this listing.</p>;
  }
  if (!open) {
    return (
      <button
        type="button"
        className="mt-2 block text-xs text-stone-500 underline hover:text-stone-800"
        onClick={() => setOpen(true)}
      >
        Report a problem
      </button>
    );
  }
  return (
    <form onSubmit={submit} className="mt-3 space-y-2 rounded-md bg-stone-50 p-3">
      <p className="text-xs text-stone-600">
        An administrator will see this with your organisation's name. The shop is not told who
        reported it.
      </p>
      <Select
        label="What is wrong?"
        options={REPORT_REASONS}
        value={reason}
        onChange={(e) => setReason(e.target.value as ReportReason)}
      />
      <Input
        label="What happened?"
        required
        maxLength={1000}
        value={details}
        onChange={(e) => setDetails(e.target.value)}
      />
      <ErrorMessage message={error} />
      <div className="flex gap-2">
        <Button type="submit" variant="danger" disabled={busy || !details.trim()}>
          Send report
        </Button>
        <Button variant="secondary" onClick={() => setOpen(false)}>
          Back
        </Button>
      </div>
    </form>
  );
}
