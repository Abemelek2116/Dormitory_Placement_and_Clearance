import { apiRequest, resetCsrfToken } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";
import type { AuthUser, RegistrationResponse, RegistrationStatusResponse } from "./types";

export async function getCurrentUser(): Promise<AuthUser> {
  return apiRequest<AuthUser>(apiEndpoints.me);
}

export async function login(username: string, password: string): Promise<AuthUser> {
  await apiRequest<{ user: AuthUser }>(apiEndpoints.login, {
    method: "POST",
    json: { username, password },
  });
  resetCsrfToken();
  return getCurrentUser();
}

export async function logout(): Promise<void> {
  await apiRequest<void>(apiEndpoints.logout, { method: "POST" });
  resetCsrfToken();
}

export interface RegistrationPayload {
  student_id: string;
  full_name: string;
  gender: string;
  department: string;
  batch: string;
  password: string;
  confirm_password: string;
}

export function submitRegistration(payload: RegistrationPayload): Promise<RegistrationResponse> {
  return apiRequest<RegistrationResponse>(apiEndpoints.registration, {
    method: "POST",
    json: payload,
  });
}

export function getRegistrationStatus(reference: string): Promise<RegistrationStatusResponse> {
  return apiRequest<RegistrationStatusResponse>(`/api/v1/registration/status/${encodeURIComponent(reference)}/`);
}
