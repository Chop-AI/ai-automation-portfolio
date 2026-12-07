export interface WarehouseSpec {
  csvName: string;
  name: string;
  id: string;
  gated: boolean;
}

/** Synthetic demo warehouses. Live ids come from configuration, never from a guessed API row. */
export const STOCK_WAREHOUSES: readonly WarehouseSpec[] = [
  { csvName: "Main", name: "Main DC", id: "910001", gated: false },
  { csvName: "North", name: "North Hub", id: "910002", gated: true },
];

export function warehouseByCsvName(raw: string): WarehouseSpec | null {
  const name = raw.trim().toLowerCase();
  return STOCK_WAREHOUSES.find((item) => item.csvName.toLowerCase() === name) ?? null;
}
