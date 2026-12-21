export type UserRole = "SYSTEM_ADMIN" | "COORDINATOR" | "PROCTOR" | "STUDENT";

export interface AuthUser {
  id: string;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: UserRole;
  display_name: string;
  is_active: boolean;
  is_superuser: boolean;
  can_verify_payment: boolean;
}

export interface RegistrationResponse {
  reference: string;
  message: string;
}

export interface RegistrationStatusResponse {
  public_reference: string;
  status: "UNDER_REVIEW" | "APPROVED" | "REJECTED" | "SUPERSEDED";
  submitted_at: string;
  message: string;
}

export interface StudentProfile {
  id: string;
  official_record: {
    student_id: string;
    full_name: string;
    gender_value: string;
    department_value: string;
    batch_value: string;
  };
  phone_number: string;
  created_at: string;
}
