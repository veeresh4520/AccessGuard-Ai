"use client";

import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";

export function LanguageChart({
  data,
}: {
  data: Array<{ name: string; percent: number; color: string }>;
}) {
  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="h-44 w-44 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="percent"
              nameKey="name"
              innerRadius={42}
              outerRadius={70}
              stroke="#FFFFFF"
              strokeWidth={2}
            >
              {data.map((entry) => (
                <Cell key={entry.name} fill={entry.color} />
              ))}
            </Pie>
            <Tooltip
              formatter={(value) => `${String(value)}%`}
              contentStyle={{
                backgroundColor: "#FFFFFF",
                borderColor: "#D5DAD3",
                borderRadius: "6px",
                fontSize: "12px",
                color: "#001E2B",
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="w-full space-y-2 text-xs">
        {data.map((lang) => (
          <li key={lang.name} className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2 text-foreground">
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: lang.color }}
              />
              {lang.name}
            </span>
            <span className="font-mono text-muted">{lang.percent}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
