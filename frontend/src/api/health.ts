import { apiRequest } from "./client";
import { apiEndpoints } from "./endpoints";

export type ServiceStatus = "ok" | "unavailable";

export interface SystemHealth {
  status: "ok" | "degraded";
  application: ServiceStatus;
  database: ServiceStatus;
}

export { ApiError } from "./client";

export function getSystemHealth(): Promise<SystemHealth> {
  return apiRequest<SystemHealth>(apiEndpoints.health);
}
