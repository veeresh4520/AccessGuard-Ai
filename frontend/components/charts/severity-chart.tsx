"use client";

import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export function SeverityChart({
  data,
}: {
  data: Array<{ severity: string; count: number; fill: string }>;
}) {
  return (
    <div className="h-56 w-full" aria-label="Sample issue severity chart">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: -20, bottom: 0 }}>
          <XAxis
            dataKey="severity"
            tick={{ fill: "#5C6C75", fontSize: 11 }}
            axisLine={{ stroke: "#D5DAD3" }}
            tickLine={false}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: "#5C6C75", fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "#FFFFFF",
              borderColor: "#D5DAD3",
              borderRadius: "6px",
              fontSize: "12px",
              color: "#001E2B",
            }}
          />
          <Bar dataKey="count" radius={[4, 4, 0, 0]}>
            {data.map((entry) => (
              <Cell key={entry.severity} fill={entry.fill} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
