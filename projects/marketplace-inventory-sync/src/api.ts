import type { SizeSku } from "./plan.js";
import type { IncomingOrder, OrderSgtinMeta } from "./sgtin.js";
import type { StockRow } from "./stocks.js";

export interface RemoteWarehouse {
  id: string;
  name: string;
}

export interface MarketplaceApi {
  listCards(): Promise<SizeSku[]>;
  listWarehouses(): Promise<RemoteWarehouse[]>;
  getStocks(warehouseId: string, chrtIds: readonly string[]): Promise<StockRow[]>;
  putStocks(warehouseId: string, rows: readonly StockRow[]): Promise<{ status: number; body: string }>;
  listNewOrders(): Promise<IncomingOrder[]>;
  createSupply(warehouseId: string): Promise<string>;
  addOrderToSupply(supplyId: string, orderId: string): Promise<void>;
  getOrderMeta(orderId: string): Promise<OrderSgtinMeta>;
  putSgtin(orderId: string, rawCode: string): Promise<void>;
}
