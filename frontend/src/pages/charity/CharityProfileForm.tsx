import { useState, type FormEvent } from "react";
import { charityApi } from "../../api/endpoints";
import LocationField from "../../components/LocationField";
import { Button, Card, ErrorMessage, Input } from "../../components/ui";
import { label } from "../../format";
import { useAction } from "../../hooks";
import { CATEGORIES, type Charity, type CharityInput } from "../../types";

const EMPTY: CharityInput = {
  name: "",
  registration_number: "",
  address: "",
  city: "",
  accepted_categories: [],
  has_refrigeration: false,
  has_freezer: false,
  collect_from: "09:00",
  collect_until: "17:00",
  max_collections_per_day: 3,
  max_travel_km: 10,
};

function toInput({
  id: _id,
  verification_status: _status,
  verification_note: _note,
  registration_number,
  ...fields
}: Charity): CharityInput {
  return {
    ...fields,
    registration_number: registration_number ?? "",
    // The API returns "09:00:00"; time inputs want hours and minutes.
    collect_from: fields.collect_from.slice(0, 5),
    collect_until: fields.collect_until.slice(0, 5),
  };
}

/** Registers a charity, or edits it when `charity` is given. */
export default function CharityProfileForm({
  charity,
  onSaved,
}: {
  charity?: Charity;
  onSaved: () => void;
}) {
  const { run, busy, error } = useAction();
  const [form, setForm] = useState<CharityInput>(() => (charity ? toInput(charity) : EMPTY));
  const [saved, setSaved] = useState(false);

  const update = (changes: Partial<CharityInput>) => {
    setForm((current) => ({ ...current, ...changes }));
    setSaved(false);
  };

  const toggle = (category: CharityInput["accepted_categories"][number]) => {
    const chosen = form.accepted_categories;
    update({
      accepted_categories: chosen.includes(category)
        ? chosen.filter((item) => item !== category)
        : [...chosen, category],
    });
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      if (charity) await charityApi.update(form);
      else await charityApi.create(form);
      setSaved(true);
      onSaved();
    });
  };

  return (
    <Card title={charity ? "Your organisation" : "Register your organisation"}>
      <form onSubmit={submit} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-3">
          <Input
            label="Organisation name"
            required
            value={form.name}
            onChange={(e) => update({ name: e.target.value })}
          />
          <Input
            label="Street address"
            required
            value={form.address}
            onChange={(e) => update({ address: e.target.value })}
          />
          <Input
            label="City"
            required
            value={form.city}
            onChange={(e) => update({ city: e.target.value })}
          />
        </div>

        <div className="max-w-sm">
          <Input
            label="Charity registration number"
            required
            minLength={3}
            maxLength={40}
            value={form.registration_number}
            onChange={(e) => update({ registration_number: e.target.value })}
          />
          <p className="mt-1 text-xs text-stone-500">
            As on the official register. An administrator checks it before you can see donations.
            Changing it or your organisation name later means being checked again.
          </p>
        </div>

        <div className="grid gap-3 sm:grid-cols-[1fr_14rem] sm:items-start">
          <LocationField value={form} onChange={update} />
          <Input
            label="Furthest you can travel (km)"
            type="number"
            min={1}
            max={200}
            required
            value={form.max_travel_km}
            onChange={(e) => update({ max_travel_km: Number(e.target.value) })}
          />
        </div>
        <p className="text-xs text-stone-500">
          The travel limit is a straight line, and applies only when the shop has saved a location
          too. Otherwise you must be in the same city.
        </p>

        <fieldset>
          <legend className="text-sm font-medium text-stone-700">Food you can accept</legend>
          <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
            {CATEGORIES.map((category) => (
              <label key={category} className="flex items-center gap-1 text-sm">
                <input
                  type="checkbox"
                  checked={form.accepted_categories.includes(category)}
                  onChange={() => toggle(category)}
                />
                {label(category)}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="flex flex-wrap gap-4 text-sm">
          <label className="flex items-center gap-1">
            <input
              type="checkbox"
              checked={form.has_refrigeration}
              onChange={(e) => update({ has_refrigeration: e.target.checked })}
            />
            We can keep food chilled
          </label>
          <label className="flex items-center gap-1">
            <input
              type="checkbox"
              checked={form.has_freezer}
              onChange={(e) => update({ has_freezer: e.target.checked })}
            />
            We can keep food frozen
          </label>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <Input
            label="Can collect from"
            type="time"
            required
            value={form.collect_from}
            onChange={(e) => update({ collect_from: e.target.value })}
          />
          <Input
            label="Can collect until"
            type="time"
            required
            value={form.collect_until}
            onChange={(e) => update({ collect_until: e.target.value })}
          />
          <Input
            label="Most collections per day"
            type="number"
            min={1}
            max={100}
            required
            value={form.max_collections_per_day}
            onChange={(e) => update({ max_collections_per_day: Number(e.target.value) })}
          />
        </div>

        <ErrorMessage message={error} />
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={busy || form.accepted_categories.length === 0}>
            Save
          </Button>
          {saved && (
            <span role="status" className="text-sm text-emerald-800">
              Saved
            </span>
          )}
        </div>
      </form>
    </Card>
  );
}
