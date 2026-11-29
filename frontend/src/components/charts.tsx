import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Table } from "./ui";

// One series per chart, so one hue and no legend: the title names what is plotted.
const SERIES = "#2a78d6";
const GRID = "#e1e0d9";
const BASELINE = "#c3c2b7";
const AXIS_TEXT = { fill: "#6f6e69", fontSize: 12 };
const VALUE_TEXT = { fill: "#52514e", fontSize: 12 };
const HOVER = { fill: "rgba(11,11,11,0.05)" };

export interface Point {
  name: string;
  value: number;
}

/** Counts over time as thin columns from a single baseline. */
export function ColumnChart({ data, unit }: { data: Point[]; unit: string }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
        <CartesianGrid vertical={false} stroke={GRID} />
        <XAxis dataKey="name" tick={AXIS_TEXT} tickLine={false} stroke={BASELINE} />
        <YAxis allowDecimals={false} tick={AXIS_TEXT} tickLine={false} axisLine={false} />
        <Tooltip cursor={HOVER} formatter={(value) => [value, unit]} />
        <Bar
          dataKey="value"
          fill={SERIES}
          maxBarSize={24}
          radius={[4, 4, 0, 0]}
          isAnimationActive={false}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Ranked horizontal bars with the figure at each tip. */
export function RankedBarChart({
  data,
  unit,
  format,
}: {
  data: Point[];
  unit: string;
  format: (value: number) => string;
}) {
  return (
    <ResponsiveContainer width="100%" height={data.length * 36 + 8}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 56, bottom: 4, left: 0 }}>
        <XAxis type="number" hide />
        <YAxis
          type="category"
          dataKey="name"
          width={130}
          tick={AXIS_TEXT}
          tickLine={false}
          stroke={BASELINE}
        />
        <Tooltip cursor={HOVER} formatter={(value) => [format(Number(value)), unit]} />
        <Bar
          dataKey="value"
          fill={SERIES}
          maxBarSize={20}
          radius={[0, 4, 4, 0]}
          isAnimationActive={false}
        >
          <LabelList
            dataKey="value"
            position="right"
            style={VALUE_TEXT}
            formatter={(value) => format(Number(value))}
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** The same figures as text, for anyone who cannot or would rather not read a chart. */
export function AsTable({ headings, rows }: { headings: string[]; rows: string[][] }) {
  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-sm text-stone-600">Show as table</summary>
      <Table headings={headings}>
        {rows.map((row) => (
          <tr key={row[0]}>
            {row.map((cell, index) => (
              <td key={index} className="tabular-nums">
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </Table>
    </details>
  );
}
