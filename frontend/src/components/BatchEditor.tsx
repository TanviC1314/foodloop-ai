import { useState, type FormEvent } from "react";
import { inventoryApi } from "../api/endpoints";
import { formatQuantity, todayInput } from "../format";
import { useAction } from "../hooks";
import type { Batch, MovementInput } from "../types";
import DonationForm from "./DonationForm";
import { Button, ErrorMessage, Input, Select } from "./ui";

/** Everything that can happen to one batch: waste, correction, date change, removal. */
export default function BatchEditor({ batch, onDone }: { batch: Batch; onDone: () => void }) {
  const { run, busy, error } = useAction();
  const [type, setType] = useState<MovementInput["movement_type"]>("waste");
  const [quantity, setQuantity] = useState("");
  const [reason, setReason] = useState("");
  const [received, setReceived] = useState(batch.received_date);
  const [expiry, setExpiry] = useState(batch.expiry_date);
  const adjusting = type === "adjustment";
  const [donating, setDonating] = useState(false);
  const canDonate = batch.product.is_donatable && batch.expiry_status !== "expired";

  const apply = (action: () => Promise<unknown>) =>
    void run(async () => {
      await action();
      onDone();
    });

  const recordMovement = (event: FormEvent) => {
    event.preventDefault();
    apply(() =>
      inventoryApi.move(batch.id, {
        movement_type: type,
        quantity,
        reason: reason.trim() || null,
      }),
    );
  };

  const saveDates = (event: FormEvent) => {
    event.preventDefault();
    apply(() =>
      inventoryApi.updateDates(batch.id, { received_date: received, expiry_date: expiry }),
    );
  };

  const remove = () => {
    const amount = `${formatQuantity(batch.quantity)} ${batch.product.unit}`;
    if (window.confirm(`Remove this batch (${amount} of ${batch.product.name})?`)) {
      apply(() => inventoryApi.remove(batch.id));
    }
  };

  return (
    <div className="space-y-3 bg-stone-50 p-2">
      <form onSubmit={recordMovement} className="grid items-end gap-3 sm:grid-cols-4">
        <Select
          label="Change"
          options={[
            { value: "waste", text: "Thrown away" },
            { value: "adjustment", text: "Count correction" },
          ]}
          value={type}
          onChange={(e) => setType(e.target.value as MovementInput["movement_type"])}
        />
        <Input
          label={adjusting ? "Add (+) or subtract (−)" : "Quantity wasted"}
          type="number"
          step="0.001"
          min={adjusting ? undefined : "0.001"}
          required
          value={quantity}
          onChange={(e) => setQuantity(e.target.value)}
        />
        <Input
          label={adjusting ? "Reason" : "Reason (optional)"}
          required={adjusting}
          maxLength={255}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        <Button type="submit" disabled={busy}>
          Record change
        </Button>
      </form>

      <form onSubmit={saveDates} className="grid items-end gap-3 sm:grid-cols-4">
        <Input
          label="Received"
          type="date"
          required
          max={todayInput()}
          value={received}
          onChange={(e) => setReceived(e.target.value)}
        />
        <Input
          label="Expires"
          type="date"
          required
          min={received}
          value={expiry}
          onChange={(e) => setExpiry(e.target.value)}
        />
        <Button type="submit" variant="secondary" disabled={busy}>
          Save dates
        </Button>
        <Button variant="danger" disabled={busy} onClick={remove}>
          Remove batch
        </Button>
      </form>
      <ErrorMessage message={error} />

      {canDonate && !donating && (
        <Button variant="secondary" onClick={() => setDonating(true)}>
          Offer for donation
        </Button>
      )}
      {donating && (
        <DonationForm
          batchId={batch.id}
          productName={batch.product.name}
          unit={batch.product.unit}
          expiryDate={batch.expiry_date}
          defaultQuantity={batch.quantity}
          onCreated={onDone}
          onCancel={() => setDonating(false)}
        />
      )}
    </div>
  );
}
