import { salesApi } from "../api/endpoints";
import CsvImport from "../components/CsvImport";
import { Card, ErrorMessage, Table } from "../components/ui";
import { formatQuantity } from "../format";
import { useResource } from "../hooks";

export default function SalesPage() {
  const sales = useResource(salesApi.recent);

  return (
    <div className="space-y-4">
      <CsvImport title="Import sales" api={salesApi} onImported={sales.reload}>
        A CSV file with the columns <code>date</code> (YYYY-MM-DD), <code>product_name</code>,{" "}
        <code>quantity_sold</code> and optionally <code>unit_price</code>: one row per product per
        day. Products must already exist: add them, or import stock first. Importing past sales does
        not change your stock.
      </CsvImport>

      <Card title="Latest sales">
        <ErrorMessage message={sales.error} />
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
