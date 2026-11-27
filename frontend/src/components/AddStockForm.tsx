import { useState, type FormEvent } from "react";
import { inventoryApi } from "../api/endpoints";
import { todayInput } from "../format";
import { useAction } from "../hooks";
import type { Product } from "../types";
import { Button, Card, ErrorMessage, Input, Select } from "./ui";

export default function AddStockForm({
  products,
  onAdded,
}: {
  products: Product[];
  onAdded: () => void;
}) {
  const { run, busy, error } = useAction();
  const [productId, setProductId] = useState(products[0].id);
  const [quantity, setQuantity] = useState("");
  const [received, setReceived] = useState(todayInput);
  const [expiry, setExpiry] = useState("");
  const unit = products.find((product) => product.id === productId)?.unit;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await inventoryApi.create({
        product_id: productId,
        quantity,
        received_date: received,
        expiry_date: expiry,
      });
      setQuantity("");
      setExpiry("");
      onAdded();
    });
  };

  return (
    <Card title="Add stock">
      <form onSubmit={submit} className="grid items-end gap-3 sm:grid-cols-5">
        <Select
          label="Product"
          options={products.map((p) => ({ value: String(p.id), text: p.name }))}
          value={productId}
          onChange={(e) => setProductId(Number(e.target.value))}
        />
        <Input
          label={`Quantity (${unit})`}
          type="number"
          min="0.001"
          step="0.001"
          required
          value={quantity}
          onChange={(e) => setQuantity(e.target.value)}
        />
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
        <Button type="submit" disabled={busy}>
          Add
        </Button>
      </form>
      <div className="mt-3">
        <ErrorMessage message={error} />
      </div>
    </Card>
  );
}
