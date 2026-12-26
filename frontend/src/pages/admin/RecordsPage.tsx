import { useCallback, useState } from "react";
import { useSearchParams } from "react-router";
import { adminApi } from "../../api/endpoints";
import { StatusBadge, statusStyle } from "../../components/DonationRow";
import Pager, { PAGE_SIZE } from "../../components/Pager";
import ReasonForm from "../../components/ReasonForm";
import { Button, Card, ErrorMessage, Select } from "../../components/ui";
import { formatDateTime, formatUnit, label } from "../../format";
import { useAction, useResource } from "../../hooks";
import type { AdminListing, DonationStatus } from "../../types";

const STATUSES = [
  { value: "all", text: "All statuses" },
  ...Object.keys(statusStyle).map((value) => ({ value, text: label(value) })),
];

function RecordCard({ record, onChanged }: { record: AdminListing; onChanged: () => void }) {
  const { run, busy, error } = useAction();
  const [removing, setRemoving] = useState(false);

  const remove = (reason: string) =>
    void run(async () => {
      await adminApi.removeDonation(record.id, reason);
      setRemoving(false);
      onChanged();
    });

  return (
    <Card>
      <p className="font-semibold">
        {record.product_name} · {formatUnit(record.quantity, record.unit)}{" "}
        <StatusBadge status={record.status} />
      </p>
      <p className="text-sm text-stone-600">
        {record.business_name}, {record.city} · listing {record.id}
        {record.charity_name && ` · ${record.charity_name}`}
      </p>
      <p className="text-sm text-stone-600">
        Pickup {formatDateTime(record.pickup_from)} to {formatDateTime(record.pickup_until)}
      </p>
      {record.notes && <p className="text-sm break-words">{record.notes}</p>}
      {record.overdue && (
        <p className="text-sm text-amber-900">
          The pickup window has ended without a confirmed collection.
        </p>
      )}
      {record.open_reports > 0 && (
        <p className="text-sm font-medium text-amber-900">
          {record.open_reports} open {record.open_reports === 1 ? "report" : "reports"}
        </p>
      )}

      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-stone-600">History</summary>
        <ul className="mt-1 space-y-1 bg-stone-50 p-2 text-stone-600">
          {record.history.map((change, index) => (
            <li key={index} className="break-words">
              {formatDateTime(change.created_at)} · {label(change.to_status)} ·{" "}
              {change.changed_by ?? "Automatic"}
              {change.note && ` · ${change.note}`}
            </li>
          ))}
        </ul>
      </details>

      <ErrorMessage message={error} />
      {removing ? (
        <ReasonForm
          label="Reason (the shop and any charity holding it will see this)"
          action="Remove listing"
          danger
          busy={busy}
          onSubmit={remove}
          onCancel={() => setRemoving(false)}
        />
      ) : (
        record.removable && (
          <Button className="mt-3" variant="danger" onClick={() => setRemoving(true)}>
            Remove listing
          </Button>
        )
      )}
    </Card>
  );
}

export default function RecordsPage() {
  const [params, setParams] = useSearchParams();
  const business = Number(params.get("business")) || undefined;
  const [status, setStatus] = useState("all");
  const [offset, setOffset] = useState(0);
  const load = useCallback(
    () =>
      adminApi.donations({
        status: status === "all" ? undefined : (status as DonationStatus),
        business_id: business,
        limit: PAGE_SIZE,
        offset,
      }),
    [status, business, offset],
  );
  const { data, error, reload } = useResource(load);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="max-w-xl text-sm text-stone-600">
          Every listing from every shop, newest first.
          {business && " Showing one business only."}
        </p>
        <div className="flex items-end gap-3">
          {business && (
            <Button
              variant="secondary"
              onClick={() => {
                setParams({});
                setOffset(0);
              }}
            >
              Show all shops
            </Button>
          )}
          <div className="w-48">
            <Select
              label="Status"
              options={STATUSES}
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setOffset(0);
              }}
            />
          </div>
        </div>
      </div>
      <ErrorMessage message={error} />
      {data?.total === 0 && <p className="text-sm text-stone-500">No listings match.</p>}
      {data?.items.map((record) => (
        <RecordCard key={record.id} record={record} onChanged={() => void reload()} />
      ))}
      {data && <Pager offset={offset} total={data.total} onChange={setOffset} />}
    </div>
  );
}
