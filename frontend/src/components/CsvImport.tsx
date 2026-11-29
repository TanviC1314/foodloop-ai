import { useState, type FormEvent, type ReactNode } from "react";
import { useAction, useResource } from "../hooks";
import type { ImportReport, ImportSummary } from "../types";
import ImportReportCard from "./ImportReportCard";
import { Button, Card, ErrorMessage, Field, Table } from "./ui";

const MAX_BYTES = 2 * 1024 * 1024;

export interface ImportApi {
  upload: (file: File) => Promise<ImportReport>;
  imports: () => Promise<ImportSummary[]>;
  report: (id: number) => Promise<ImportReport>;
}

/**
 * Upload a CSV, read the result and look back at earlier uploads.
 * `api` must be a stable reference; `children` explains the file format.
 */
export default function CsvImport({
  title,
  api,
  onImported,
  children,
}: {
  title: string;
  api: ImportApi;
  onImported: () => Promise<unknown>;
  children: ReactNode;
}) {
  const imports = useResource(api.imports);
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
      setReport(await api.upload(file));
      form.reset();
      setFile(null);
      await Promise.all([imports.reload(), onImported()]);
    });
  };

  const show = (id: number) => void run(async () => setReport(await api.report(id)));

  return (
    <div className="space-y-4">
      <Card title={title}>
        <p className="mb-3 text-sm text-stone-600">{children}</p>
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
            message={
              tooLarge ? "The file is larger than 2 MB. Split it up." : error || imports.error
            }
          />
        </div>

        {!!imports.data?.length && (
          <details className="text-sm">
            <summary className="cursor-pointer text-stone-600">Previous imports</summary>
            <Table headings={["When", "File", "Saved", "Duplicates", "Rejected", ""]}>
              {imports.data.map((item) => (
                <tr key={item.id}>
                  <td className="whitespace-nowrap">
                    {new Date(item.created_at).toLocaleString()}
                  </td>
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
          </details>
        )}
      </Card>

      {report && <ImportReportCard report={report} />}
    </div>
  );
}
