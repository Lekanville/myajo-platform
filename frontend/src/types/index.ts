export type CycleFrequency = "weekly" | "monthly";
export const CycleFrequency = {
  WEEKLY: "weekly",
  MONTHLY: "monthly",
} as const;

export type GroupStatus = "pending" | "active" | "completed";
export const GroupStatus = {
  PENDING: "pending",
  ACTIVE: "active",
  COMPLETED: "completed",
} as const;

export type MemberRole = "admin" | "member";
export const MemberRole = {
  ADMIN: "admin",
  MEMBER: "member",
} as const;

export type TransactionStatus =
  | "pending"
  | "verified"
  | "rejected"
  | "completed";
export const TransactionStatus = {
  PENDING: "pending",
  VERIFIED: "verified",
  REJECTED: "rejected",
  COMPLETED: "completed",
} as const;

export type SwapStatus = "pending" | "approved" | "rejected" | "expired";
export const SwapStatus = {
  PENDING: "pending",
  APPROVED: "approved",
  REJECTED: "rejected",
  EXPIRED: "expired",
} as const;

export interface User {
  id: string;
  email: string;
  username: string;
  first_name: string;
  last_name: string;
  other_names: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Group {
  id: string;
  name: string;
  description: string | null;
  creator_id: string;
  total_slots: number;
  contribution_amount: number;
  cycle_frequency: CycleFrequency;
  start_date: string;
  status: GroupStatus;
  created_at: string;
}

export interface Membership {
  id: string;
  user_id: string;
  group_id: string;
  role: MemberRole;
  payout_order: number;
  joined_at: string;
}

export interface Contribution {
  id: string;
  group_id: string;
  membership_id: string;
  cycle_number: number;
  amount: number;
  status: TransactionStatus;
  payment_reference: string | null;
  paid_at: string | null;
  created_at: string;
}

export interface Payout {
  id: string;
  group_id: string;
  membership_id: string;
  cycle_number: number;
  amount: number;
  status: TransactionStatus;
  paid_at: string | null;
  created_at: string;
}

export interface SwapRequest {
  id: string;
  group_id: string;
  requester_id: string;
  receiver_id: string;
  status: SwapStatus;
  created_at: string;
  updated_at: string;
}
