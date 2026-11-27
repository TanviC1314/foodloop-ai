import { useState, type FormEvent } from "react";
import { salesApi } from "../api/endpoints";
import ImportReportCard from "../components/ImportReportCard";
import { Button, Card, ErrorMessage, Field, Table } from "../components/ui";
import { formatQuantity } from "../format";
import { useAction, useResource } from "../hooks";
import type { ImportReport } from "../types";

const MAX_BYTES = 2 * 1024 * 1024;

export default function SalesPage() {
  const imports = useResource(salesApi.imports);
  const sales = useResource(salesApi.recent);
  const { run, busy, error } = useAction();
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<ImportReport>();
  const tooLarge = !!file && file.size > MAX_BYTES;

  const upload = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!file || tooLarge) return;
    const form = event.currentTarget;
    setReport(undefined);
    void run(async () => {
      setReport(await salesApi.upload(file));
      form.reset();
      setFile(null);
      await Promise.all([imports.reload(), sales.reload()]);
    });
  };

  const show = (id: number) => void run(async () => setReport(await salesApi.report(id)));

  return (
    <div className="space-y-4">
      <Card title="Import sales">
        <p className="mb-3 text-sm text-stone-600">
          A CSV file with the columns <code>date</code> (YYYY-MM-DD), <code>product_name</code>,{" "}
          <code>quantity_sold</code> and optionally <code>unit_price</code>: one row per product per
          day. Products must already exist. Importing past sales does not change your stock.
        </p>
        <form onSubmit={upload} className="flex flex-wrap items-end gap-3">
          <Field label="CSV file">
            <input
              type="file"
              accept=".csv,text/csv"
              required
              className="block text-sm file:mr-3 file:rounded-md file:border file:border-solid file:border-stone-300 file:bg-white file:px-3 file:py-2 file:text-sm file:font-medium hover:file:bg-stone-100"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </Field>
          <Button type="submit" disabled={busy || tooLarge}>
            {busy ? "Working…" : "Upload"}
          </Button>
        </form>
        <div className="mt-3">
          <ErrorMessage
            message={tooLarge ? "The file is larger than 2 MB. Split it up." : error}
          />
        </div>
      </Card>

      {report && <ImportReportCard report={report} />}

      <ErrorMessage message={imports.error || sales.error} />

      {!!imports.data?.length && (
        <Card title="Previous imports">
          <Table headings={["When", "File", "Saved", "Duplicates", "Rejected", ""]}>
            {imports.data.map((item) => (
              <tr key={item.id}>
                <td className="whitespace-nowrap">{new Date(item.created_at).toLocaleString()}</td>
                <td>{item.filename}</td>
                <td>{item.rows_imported}</td>
                <td>{item.rows_duplicate}</td>
                <td>{item.rows_rejected}</td>
                <td className="text-right">
                  <Button variant="secondary" disabled={busy} onClick={() => show(item.id)}>
                    Report
                  </Button>
                </td>
              </tr>
            ))}
          </Table>
        </Card>
      )}

      <Card title="Latest sales">
        {sales.data?.length === 0 && <p className="text-sm text-stone-500">No sales yet.</p>}
        {!!sales.data?.length && (
          <Table headings={["Date", "Product", "Quantity", "Unit price"]}>
            {sales.data.map((sale) => (
              <tr key={sale.id}>
                <td>{sale.sale_date}</td>
                <td>{sale.product_name}</td>
                <td>{formatQuantity(sale.quantity)}</td>
                <td>{sale.unit_price ?? "—"}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  );
}
