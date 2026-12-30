import { salesApi } from "../api/endpoints";
import CsvImport from "../components/CsvImport";
import { Card, ErrorMessage, Table } from "../components/ui";
import { formatQuantity } from "../format";
import { useAction, useResource } from "../hooks";

export default function SalesPage() {
  const sales = useResource(salesApi.recent);
  const action = useAction();
  const mark = (id: number, soldOut: boolean) =>
    void action.run(async () => {
      await salesApi.setSoldOut(id, soldOut);
      await sales.reload();
    });

  return (
    <div className="space-y-4">
      <CsvImport title="Import sales" api={salesApi} onImported={sales.reload}>
        A CSV file with the columns <code>date</code> (YYYY-MM-DD), <code>product_name</code>,{" "}
        <code>quantity_sold</code> and optionally <code>unit_price</code> and <code>sold_out</code>{" "}
        (yes or no): one row per product per day. Products must already exist: add them, or import
        stock first. Importing past sales does not change your stock.
      </CsvImport>

      <Card title="Latest sales">
        <p className="mb-2 text-sm text-stone-600">
          Tick <strong>Sold out</strong> where stock ran out. Forecasts then allow for the sales you
          could not make.
        </p>
        <ErrorMessage message={action.error || sales.error} />
        {sales.data?.length === 0 && <p className="text-sm text-stone-500">No sales yet.</p>}
        {!!sales.data?.length && (
          <Table headings={["Date", "Product", "Quantity", "Unit price", "Sold out"]}>
            {sales.data.map((sale) => (
              <tr key={sale.id}>
                <td>{sale.sale_date}</td>
                <td>{sale.product_name}</td>
                <td>{formatQuantity(sale.quantity)}</td>
                <td>{sale.unit_price ?? "—"}</td>
                <td>
                  <input
                    type="checkbox"
                    className="size-4 accent-emerald-700"
                    aria-label={`${sale.product_name} sold out on ${sale.sale_date}`}
                    checked={sale.sold_out}
                    disabled={action.busy}
                    onChange={(e) => mark(sale.id, e.target.checked)}
                  />
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  );
}
