import { useState, type FormEvent } from "react";
import { businessApi } from "../api/endpoints";
import LocationField from "../components/LocationField";
import { Button, Card, ErrorMessage, Input, Select } from "../components/ui";
import { useAction } from "../hooks";
import { BUSINESS_TYPES, type Business, type BusinessInput } from "../types";

const EMPTY: BusinessInput = { name: "", business_type: "cafe", address: "", city: "" };

/** Registers a business, or edits it when `business` is given. */
export default function BusinessProfileForm({
  business,
  onSaved,
}: {
  business?: Business;
  onSaved: () => void;
}) {
  const { run, busy, error } = useAction();
  const [form, setForm] = useState<BusinessInput>(() => {
    if (!business) return EMPTY;
    const { id: _, ...fields } = business;
    return fields;
  });
  const [saved, setSaved] = useState(false);

  const update = (changes: Partial<BusinessInput>) => {
    setForm((current) => ({ ...current, ...changes }));
    setSaved(false);
  };

  const set = (field: keyof BusinessInput) => (event: { target: { value: string } }) =>
    update({ [field]: event.target.value });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      if (business) await businessApi.update(form);
      else await businessApi.create(form);
      setSaved(true);
      onSaved();
    });
  };

  return (
    <div className="mx-auto max-w-xl">
      <Card title={business ? "Your business" : "Register your business"}>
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
          <LocationField value={form} onChange={update} />
          <ErrorMessage message={error} />
          <div className="flex items-center gap-3">
            <Button type="submit" disabled={busy}>
              Save business
            </Button>
            {saved && (
              <span role="status" className="text-sm text-emerald-800">
                Saved
              </span>
            )}
          </div>
        </form>
      </Card>
    </div>
  );
}
