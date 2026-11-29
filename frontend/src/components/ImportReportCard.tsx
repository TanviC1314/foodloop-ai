import { label } from "../format";
import type { ImportReport } from "../types";
import { Card, Table } from "./ui";

export default function ImportReportCard({ report }: { report: ImportReport }) {
  return (
    <Card title={`Result for ${report.filename}`}>
      <p role="status" className="text-sm">
        {report.rows_imported} of {report.rows_total} rows saved · {report.rows_duplicate}{" "}
        duplicates skipped · {report.rows_rejected} rejected
      </p>
      {!!report.products_created?.length && (
        <p className="mt-1 text-sm">New products: {report.products_created.join(", ")}</p>
      )}
      {report.ignored_columns.length > 0 && (
        <p className="mt-1 text-sm text-amber-900">
          Ignored columns: {report.ignored_columns.join(", ")}
        </p>
      )}
      {report.issues.length > 0 && (
        <div className="mt-3 max-h-80 overflow-y-auto">
          <Table headings={["Row", "Result", "Why"]}>
            {report.issues.map((issue) => (
              <tr key={issue.row}>
                <td>{issue.row}</td>
                <td className={issue.kind === "error" ? "text-red-700" : "text-stone-500"}>
                  {issue.kind === "error" ? "Rejected" : label(issue.kind)}
                </td>
                <td>{issue.message}</td>
              </tr>
            ))}
          </Table>
        </div>
      )}
      {report.issues_truncated && (
        <p className="mt-2 text-sm text-stone-500">
          Only the first {report.issues.length} problem rows are listed.
        </p>
      )}
    </Card>
  );
}
