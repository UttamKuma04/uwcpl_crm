/**
 * API contract types.
 *
 * These mirror the DRF serializers by hand. The payoff is that renaming a
 * status or a role breaks the build rather than the demo — and the full schema
 * is published at /api/schema/ if these ever need regenerating.
 */

export type Role =
  | 'SALES'
  | 'TEAM_LEADER'
  | 'DESIGN_MANAGER'
  | 'ACCOUNTS'
  | 'ADMIN'
  | 'TECHNICIAN';

export type EnquiryStatus =
  | 'NEW'
  | 'CLASSIFIED'
  | 'ROUTED'
  | 'TL_ASSIGNED'
  | 'VISIT_ASSIGNED'
  | 'IN_PROGRESS'
  | 'SUBMITTED'
  | 'APPROVED'
  | 'REJECTED'
  | 'QUOTED'
  | 'WON'
  | 'LOST';

export type TaskStatus = 'ASSIGNED' | 'IN_PROGRESS' | 'SUBMITTED' | 'APPROVED' | 'REJECTED';
export type EnquiryType = 'DIRECT_QUOTATION' | 'SITE_VISIT';
export type Segment = 'PLANTS' | 'CHEMICALS' | 'SPARES_SERVICES';

/** The menu keys /me/ returns. The server decides which ones a role gets. */
export type MenuKey =
  | 'dashboard'
  | 'enquiries'
  | 'tasks'
  | 'quotations'
  | 'followups'
  | 'price-master'
  | 'admin';

export interface Me {
  id: number;
  email: string;
  full_name: string;
  phone: string;
  role: Role;
  actions: string[];
  menus: MenuKey[];
}

export interface UserSummary {
  id: number;
  full_name: string;
  email: string;
  role: Role;
}

export interface LookupRow {
  id: number;
  code: string;
  label: string;
}

export interface Lookups {
  source_channels: (LookupRow & { sort_order: number })[];
  plant_types: LookupRow[];
  lost_reasons: LookupRow[];
  segments: { code: Segment; label: string }[];
  enquiry_types: { code: EnquiryType; label: string }[];
}

export interface Customer {
  id: number;
  name: string;
  contact_person: string;
  phone: string;
  email: string;
  city: string;
  state: string;
  created_at: string;
}

export interface EnquiryListRow {
  id: number;
  code: string;
  customer_name: string;
  customer_city: string;
  source_label: string;
  enquiry_type: EnquiryType | '';
  segment: Segment | '';
  plant_type_code: string | null;
  status: EnquiryStatus;
  status_label: string;
  is_critical: boolean;
  escalated_at: string | null;
  owner_name: string | null;
  assigned_tl_name: string | null;
  next_follow_up_date: string | null;
  po_amount: string | null;
  order_date: string | null;
  created_at: string;
}

export interface EnquiryEvent {
  id: number;
  from_status: string;
  to_status: string;
  actor: UserSummary | null;
  comment: string;
  created_at: string;
}

export interface TaskSummary {
  id: number;
  status: TaskStatus;
  status_label: string;
  assigned_to_name: string;
  assigned_by_name: string;
  due_date: string | null;
  started_at: string | null;
  submitted_at: string | null;
  created_at: string;
}

export interface QuotationSummary {
  id: number;
  version: number;
  status: 'DRAFT' | 'SENT' | 'SUPERSEDED';
  status_label: string;
  subtotal: string;
  tax_total: string;
  grand_total: string;
  valid_until: string | null;
  sent_at: string | null;
  created_at: string;
}

export interface FollowUp {
  id: number;
  remark: string;
  next_follow_up_date: string;
  created_by: UserSummary | null;
  created_at: string;
}

export interface Enquiry {
  id: number;
  code: string;
  customer: Customer;
  source: LookupRow & { sort_order: number };
  requirement: string;
  enquiry_type: EnquiryType | '';
  segment: Segment | '';
  plant_type: LookupRow | null;
  status: EnquiryStatus;
  status_label: string;
  is_critical: boolean;
  escalated_at: string | null;
  owner: UserSummary | null;
  assigned_tl: UserSummary | null;
  next_follow_up_date: string | null;
  po_amount: string | null;
  order_date: string | null;
  lost_reason: LookupRow | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
  events: EnquiryEvent[];
  tasks: TaskSummary[];
  quotations: QuotationSummary[];
  followups: FollowUp[];
}

export interface RoutingSuggestion {
  assign_to_role: Role;
  assign_to_user: { id: number; full_name: string; role: Role } | null;
}

export interface PriceItem {
  id: number;
  item_code: string;
  description: string;
  uom: string;
  unit_price: string;
  gst_rate: string;
  category: string;
  is_active: boolean;
  effective_from: string;
}

export interface QuotationItem {
  id: number;
  price_master: number | null;
  item_code: string;
  description: string;
  uom: string;
  qty: string;
  unit_price: string;
  discount_pct: string;
  gst_rate: string;
  line_total: string;
}

export interface Quotation extends QuotationSummary {
  enquiry: number;
  enquiry_code: string;
  customer_name: string;
  terms: string;
  pdf_key: string;
  created_by: UserSummary | null;
  items: QuotationItem[];
}

export interface SiteTask {
  id: number;
  enquiry: number;
  enquiry_code: string;
  customer_name: string;
  customer_city: string;
  requirement: string;
  plant_type_code: string | null;
  assigned_to: UserSummary;
  assigned_by: UserSummary;
  status: TaskStatus;
  status_label: string;
  due_date: string | null;
  instructions: string;
  started_at: string | null;
  submitted_at: string | null;
  created_at: string;
  latest_report_id: number | null;
}

export interface TaskEvent extends EnquiryEvent {}

export interface SitePhoto {
  id: number;
  client_uuid: string;
  storage_key: string;
  url: string;
  taken_at: string | null;
  gps_lat: string | null;
  gps_lng: string | null;
  checksum: string;
  sort_order: number;
}

export interface SiteReport {
  id: number;
  task: number;
  task_status: TaskStatus;
  enquiry_code: string;
  customer_name: string;
  technician_name: string;
  client_uuid: string;
  attempt: number;
  plant_type: LookupRow | null;
  height: string;
  width: string;
  unit: string;
  erection_location: string;
  layout_notes: string;
  water_sample_id: string;
  captured_at: string | null;
  gps_lat: string | null;
  gps_lng: string | null;
  submitted_at: string | null;
  review_comment: string;
  reviewed_by: UserSummary | null;
  reviewed_at: string | null;
  photos: SitePhoto[];
  created_at: string;
}

export interface DashboardSummary {
  total: number;
  quoted: number;
  won: number;
  lost: number;
  decided: number;
  open: number;
  won_value: string;
  conversion_rate: number;
  conversion_rate_definition: string;
  date_from: string;
  date_to: string;
  scope: Role;
}

export interface DueFollowUpRow {
  id: number;
  code: string;
  customer_name: string;
  customer_city: string;
  phone: string;
  source_label: string;
  owner_name: string | null;
  status: EnquiryStatus;
  status_label: string;
  requirement: string;
  next_follow_up_date: string;
  age_days: number;
  ageing_bucket: '0-30' | '31-90' | '90+';
}

export interface DueFollowUps {
  ageing_definition: string;
  buckets: Record<string, number>;
  total: number;
  results: DueFollowUpRow[];
}

/** Cursor pagination: next/previous links, deliberately no total count. */
export interface Page<T> {
  next: string | null;
  previous: string | null;
  results: T[];
}

/** The single error shape the DRF exception handler returns for every failure. */
export interface ApiErrorBody {
  detail: string;
  code: string;
  fields: Record<string, string[]>;
}
