import { useState, type FormEvent } from "react";
import { donationApi } from "../api/endpoints";
import { toLocalInput } from "../format";
import { useAction } from "../hooks";
import type { Product } from "../types";
import { Button, ErrorMessage, Input } from "./ui";

const HOURS_TO_COLLECT = 4;

/** Four hours from now, but never past the end of the expiry date. */
function defaultPickup(expiryDate: string) {
  const now = new Date();
  const later = new Date(now.getTime() + HOURS_TO_COLLECT * 3_600_000);
  const lastMoment = new Date(`${expiryDate}T23:59`);
  return { from: toLocalInput(now), until: toLocalInput(later < lastMoment ? later : lastMoment) };
}

export default function DonationForm({
  batchId,
  productName,
  unit,
  expiryDate,
  defaultQuantity,
  onCreated,
  onCancel,
}: {
  batchId: number;
  productName: string;
  unit: Product["unit"];
  expiryDate: string;
  defaultQuantity: string;
  onCreated: () => void;
  onCancel: () => void;
}) {
  const { run, busy, error } = useAction();
  const [pickup] = useState(() => defaultPickup(expiryDate));
  const [quantity, setQuantity] = useState(() => String(Number(defaultQuantity)));
  const [from, setFrom] = useState(pickup.from);
  const [until, setUntil] = useState(pickup.until);
  const [notes, setNotes] = useState("");
  const [safe, setSafe] = useState(false);
  const whole = unit === "unit" || unit === "pack";

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await donationApi.create({
        batch_id: batchId,
        quantity,
        pickup_from: new Date(from).toISOString(),
        pickup_until: new Date(until).toISOString(),
        notes: notes.trim() || null,
        food_safety_confirmed: true,
      });
      onCreated();
    });
  };

  return (
    <form onSubmit={submit} className="space-y-3 rounded-md border border-sky-200 bg-sky-50 p-3">
      <p className="text-sm font-medium">Offer {productName} for donation</p>
      <div className="grid items-end gap-3 sm:grid-cols-3">
        <Input
          label={`Quantity (${unit})`}
          type="number"
          required
          min={whole ? 1 : 0.001}
          step={whole ? 1 : 0.001}
          value={quantity}
          onChange={(e) => setQuantity(e.target.value)}
        />
        <Input
          label="Collect from"
          type="datetime-local"
          required
          value={from}
          onChange={(e) => setFrom(e.target.value)}
        />
        <Input
          label="Collect by"
          type="datetime-local"
          required
          min={from}
          max={`${expiryDate}T23:59`}
          value={until}
          onChange={(e) => setUntil(e.target.value)}
        />
      </div>
      <Input
        label="Notes: allergens, where to collect (optional)"
        maxLength={500}
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
      />
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          required
          className="mt-1"
          checked={safe}
          onChange={(e) => setSafe(e.target.checked)}
        />
        I confirm this food is safe to eat and has been stored correctly.
      </label>
      <ErrorMessage message={error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          Create listing
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          Close
        </Button>
      </div>
    </form>
  );
}
