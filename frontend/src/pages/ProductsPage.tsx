import { useState, type FormEvent } from "react";
import { productApi } from "../api/endpoints";
import { Button, Card, ErrorMessage, Input, Select, Table } from "../components/ui";
import { label } from "../format";
import { useAction, useResource } from "../hooks";
import { CATEGORIES, STORAGE, UNITS, type Product, type ProductInput } from "../types";

const EMPTY: ProductInput = {
  name: "",
  category: "bakery",
  unit: "unit",
  unit_price: "",
  storage: "ambient",
  is_donatable: true,
};

export default function ProductsPage() {
  const products = useResource(productApi.list);
  const { run, busy, error } = useAction();
  const [form, setForm] = useState<ProductInput>(EMPTY);
  const [editingId, setEditingId] = useState<number | null>(null);

  const set = (field: keyof ProductInput) => (event: { target: { value: string } }) =>
    setForm({ ...form, [field]: event.target.value });

  const stopEditing = () => {
    setEditingId(null);
    setForm(EMPTY);
  };

  const edit = ({ id, ...fields }: Product) => {
    setEditingId(id);
    setForm(fields);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      if (editingId === null) await productApi.create(form);
      else await productApi.update(editingId, form);
      stopEditing();
      await products.reload();
    });
  };

  const remove = (product: Product) => {
    if (!window.confirm(`Delete ${product.name}?`)) return;
    void run(async () => {
      await productApi.remove(product.id);
      if (editingId === product.id) stopEditing();
      await products.reload();
    });
  };

  return (
    <div className="space-y-4">
      <Card title={editingId === null ? "Add a product" : "Edit product"}>
        <form onSubmit={submit} className="grid items-end gap-3 sm:grid-cols-3">
          <Input label="Name" required maxLength={120} value={form.name} onChange={set("name")} />
          <Select
            label="Category"
            options={CATEGORIES}
            value={form.category}
            onChange={set("category")}
          />
          <Select label="Unit" options={UNITS} value={form.unit} onChange={set("unit")} />
          <Input
            label="Price per unit"
            type="number"
            min="0"
            step="0.01"
            required
            value={form.unit_price}
            onChange={set("unit_price")}
          />
          <Select
            label="Storage"
            options={STORAGE}
            value={form.storage}
            onChange={set("storage")}
          />
          <label className="flex items-center gap-2 py-2 text-sm">
            <input
              type="checkbox"
              checked={form.is_donatable}
              onChange={(e) => setForm({ ...form, is_donatable: e.target.checked })}
            />
            Can be donated
          </label>
          <div className="flex gap-2">
            <Button type="submit" disabled={busy}>
              {editingId === null ? "Add product" : "Save changes"}
            </Button>
            {editingId !== null && (
              <Button variant="secondary" onClick={stopEditing}>
                Cancel
              </Button>
            )}
          </div>
        </form>
      </Card>

      <ErrorMessage message={error || products.error} />

      <Card title="Products">
        {products.data?.length === 0 && <p className="text-sm text-stone-500">No products yet.</p>}
        {!!products.data?.length && (
          <Table headings={["Name", "Category", "Price", "Storage", "Donatable", ""]}>
            {products.data.map((product) => (
              <tr key={product.id}>
                <td className="font-medium">{product.name}</td>
                <td>{label(product.category)}</td>
                <td>
                  {product.unit_price} / {product.unit}
                </td>
                <td>{label(product.storage)}</td>
                <td>{product.is_donatable ? "Yes" : "No"}</td>
                <td className="space-x-2 text-right whitespace-nowrap">
                  <Button variant="secondary" onClick={() => edit(product)}>
                    Edit
                  </Button>
                  <Button variant="danger" disabled={busy} onClick={() => remove(product)}>
                    Delete
                  </Button>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  );
}
