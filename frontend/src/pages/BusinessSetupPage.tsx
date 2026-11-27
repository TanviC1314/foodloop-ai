import { useState, type FormEvent } from "react";
import { businessApi } from "../api/endpoints";
import { Button, Card, ErrorMessage, Input, Select } from "../components/ui";
import { useAction } from "../hooks";
import { BUSINESS_TYPES, type BusinessInput } from "../types";

export default function BusinessSetupPage({ onCreated }: { onCreated: () => void }) {
  const { run, busy, error } = useAction();
  const [form, setForm] = useState<BusinessInput>({
    name: "",
    business_type: "cafe",
    address: "",
    city: "",
  });

  const set = (field: keyof BusinessInput) => (event: { target: { value: string } }) =>
    setForm({ ...form, [field]: event.target.value });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await businessApi.create(form);
      onCreated();
    });
  };

  return (
    <div className="mx-auto max-w-md">
      <Card title="Register your business">
        <form onSubmit={submit} className="space-y-3">
          <Input label="Business name" required value={form.name} onChange={set("name")} />
          <Select
            label="Type"
            options={BUSINESS_TYPES}
            value={form.business_type}
            onChange={set("business_type")}
          />
          <Input label="Street address" required value={form.address} onChange={set("address")} />
          <Input label="City" required value={form.city} onChange={set("city")} />
          <ErrorMessage message={error} />
          <Button type="submit" disabled={busy}>
            Save business
          </Button>
        </form>
      </Card>
    </div>
  );
}
