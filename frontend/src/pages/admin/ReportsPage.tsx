import { useCallback, useState } from "react";
import { adminApi } from "../../api/endpoints";
import { StatusBadge } from "../../components/DonationRow";
import ReasonForm from "../../components/ReasonForm";
import { REPORT_REASONS } from "../../components/ReportListing";
import { Button, Card, ErrorMessage, Select } from "../../components/ui";
import { formatDateTime, formatUnit, label } from "../../format";
import { useAction, useResource } from "../../hooks";
import type { AdminReport } from "../../types";

const FILTERS = [
  { value: "open", text: "Waiting for a decision" },
  { value: "upheld", text: "Upheld" },
  { value: "dismissed", text: "Dismissed" },
  { value: "all", text: "All" },
];

const reasonText = (reason: AdminReport["reason"]) =>
  REPORT_REASONS.find((item) => item.value === reason)?.text ?? label(reason);

function ReportCard({ report, onChanged }: { report: AdminReport; onChanged: () => void }) {
  const { run, busy, error } = useAction();
  const [deciding, setDeciding] = useState<"uphold" | "dismiss" | null>(null);

  const decide = (note: string) =>
    void run(async () => {
      await adminApi[deciding!](report.id, note);
      onChanged();
    });

  const upholdText = report.removable ? "Uphold and remove listing" : "Uphold";

  return (
    <Card title={reasonText(report.reason)}>
      <p className="text-sm break-words">{report.details}</p>
      <p className="mt-1 text-xs text-stone-500">
        {report.charity_name} · {formatDateTime(report.created_at)}
      </p>

      <div className="mt-3 rounded-md bg-stone-50 p-3 text-sm">
        <p className="font-medium">
          {report.product_name} · {formatUnit(report.quantity, report.unit)}{" "}
          <StatusBadge status={report.listing_status} />
        </p>
        <p className="text-stone-600">
          {report.business_name}, {report.city} · listing {report.listing_id}
        </p>
        {report.listing_notes && <p className="break-words">{report.listing_notes}</p>}
      </div>

      {report.status !== "open" && (
        <p className="mt-2 text-sm">
          <span className="font-medium">{label(report.status)}</span>
          {report.resolved_at && ` ${formatDateTime(report.resolved_at)}`}: {report.resolution_note}
        </p>
      )}
      <ErrorMessage message={error} />

      {report.status === "open" &&
        (deciding ? (
          <ReasonForm
            key={deciding}
            label={`Note (${report.charity_name} will see it${
              deciding === "uphold" && report.removable ? ", and so will the shop" : ""
            })`}
            action={deciding === "uphold" ? upholdText : "Dismiss report"}
            danger={deciding === "uphold" && report.removable}
            busy={busy}
            onSubmit={decide}
            onCancel={() => setDeciding(null)}
          />
        ) : (
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="danger" onClick={() => setDeciding("uphold")}>
              {upholdText}
            </Button>
            <Button variant="secondary" onClick={() => setDeciding("dismiss")}>
              Dismiss
            </Button>
          </div>
        ))}
    </Card>
  );
}

export default function ReportsPage({ onChanged }: { onChanged: () => void }) {
  const [filter, setFilter] = useState("open");
  const load = useCallback(() => adminApi.reports(filter), [filter]);
  const { data, error, reload } = useResource(load);

  const refresh = () => {
    void reload();
    onChanged();
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="max-w-xl text-sm text-stone-600">
          Problems charities have reported. Nothing happens to a listing until you decide.
        </p>
        <div className="w-56">
          <Select
            label="Show"
            options={FILTERS}
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </div>
      </div>
      <ErrorMessage message={error} />
      {data?.length === 0 && <p className="text-sm text-stone-500">No reports to show.</p>}
      {data?.map((report) => (
        <ReportCard key={report.id} report={report} onChanged={refresh} />
      ))}
    </div>
  );
}
