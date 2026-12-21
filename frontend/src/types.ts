export type Choice = { value: string; label: string }

export type Person = { id: number; name: string }

export type StaffMember = Person & {
  roles: string[]
  role_labels: string[]
  username?: string
  region?: string
  specialization?: string
  phone?: string
  personnel_number?: string
  orders_in_progress?: number
}

export type NameRef = { id: number; name: string; address?: string }

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] }

export type Matches = {
  appeals: Array<{
    id: number
    number: string
    person_name: string
    phone?: string
    status: string
    status_label: string
    created_at: string
  }>
  contacts: Array<{ id: number; full_name: string; phone: string }>
  orders?: Array<{ id: number; number: string; stage: string; stage_label: string; created_at: string }>
}

export type SessionUser = {
  id: number
  username: string
  name: string
  roles: string[]
  role_labels: string[]
  capabilities: string[]
  permissions_enforced: boolean
}

export type OrderAccess = {
  edit_summary: boolean
  edit_logistics: boolean
  edit_lines: boolean
  add_lines: boolean
  edit_contacts: boolean
  edit_deceased: boolean
  see_money: boolean
  see_settlement: boolean
  edit_settlement: boolean
  record_payment: boolean
  confirm_payment: boolean
  set_discount: boolean
  decide_approval: boolean
  handoff: boolean
  edit_documents: boolean
  close_order: boolean
  reconcile_payment: boolean
  intake_only: boolean
  edit_stage: boolean
  accept_order: boolean
  take_appeal: boolean
  annul_order: boolean
  delete_order: boolean
  request_cancellation: boolean
  request_change: boolean
  mark_ready: boolean
  finish_checkout: boolean
  open_editing: boolean
  close_editing: boolean
}

export type Meta = {
  permissions_enforced: boolean
  appeal_statuses: Choice[]
  appeal_channels: Choice[]
  order_stages: Choice[]
  settlement_statuses: Choice[]
  line_statuses: Choice[]
  line_deliveries: Choice[]
  assignment_statuses: Choice[]
  payment_methods: Choice[]
  payment_confirms: Choice[]
  document_approvals: Choice[]
  contact_roles: Choice[]
  preferred_channels: Choice[]
  task_kinds: Choice[]
  task_statuses: Choice[]
  deal_stages: Choice[]
  deal_outcomes: Choice[]
  call_directions: Choice[]
}

export type Appeal = {
  id: number
  number: string
  channel: string
  channel_label: string
  source: NameRef | null
  phone: string
  person_name: string
  summary: string
  dispatcher: Person | null
  morgue?: { id: number; name: string; address?: string } | null
  burial_place?: { id: number; name: string; address?: string } | null
  agent: Person | null
  status: string
  status_label: string
  next_step: string
  task_due: string | null
  reason: string
  deal: { id: number; number: string; stage: string; stage_label: string } | null
  duplicate_of: { id: number; number: string } | null
  is_test: boolean
  possible_matches: Matches
  phone_withheld: boolean
  phone_hidden: boolean
  will_call_at: string | null
  is_repeat: boolean
  recommender: NameRef | null
  attracted_by: Person | null
  assigned_at: string | null
  accepted_at: string | null
  can_delete?: boolean
  created_at: string
}

export type AppealHistoryItem = {
  id: number
  number: string
  person_name: string
  phone: string
  status: string
  status_label: string
  source: NameRef | null
  created_at: string
}

export type Company = {
  id: number
  name: string
  phone: string
  note: string
  source: NameRef | null
  is_test: boolean
  created_at: string
  contacts: Array<{ id: number; full_name: string; phone: string }>
  appeals: AppealHistoryItem[]
}

export type Contact = {
  id: number
  full_name: string
  phone: string
  phone_hidden?: boolean
  extra_contacts: string
  company: NameRef | null
  source: NameRef | null
  preferred_channel: string
  preferred_label: string
  is_test: boolean
  created_at: string
  possible_matches: Matches
  linked_orders: Array<{
    id: number
    number: string
    role: string
    role_label: string
    stage: string
    stage_label: string
    deceased_name?: string
    customer_name?: string
    customer_phone?: string
    phone_hidden?: boolean
    client_address?: string
    morgue_name?: string
    delivery_at?: string | null
    burial_place_name?: string
    burial_at?: string | null
  }>
  appeals: AppealHistoryItem[]
}

export type Funnel = {
  id: number
  name: string
  source: NameRef | null
  is_default: boolean
  is_test: boolean
}

export type Deal = {
  id: number
  number: string
  title: string
  funnel: NameRef
  contact: NameRef | null
  company: NameRef | null
  source: NameRef | null
  appeal: { id: number; number: string } | null
  agent: Person | null
  stage: string
  stage_label: string
  outcome: string
  outcome_label: string
  is_test: boolean
  created_at: string
}

export type CallLog = {
  id: number
  direction: string
  direction_label: string
  phone: string
  person_name: string
  started_at: string
  duration_seconds: number | null
  source: NameRef | null
  contact: NameRef | null
  appeal: { id: number; number: string } | null
  note: string
  download_url: string | null
  is_test: boolean
  created_by: Person | null
  created_at: string
}

export type Deceased = {
  id: number
  full_name: string
  birth_date: string | null
  death_date: string | null
  death_place: string
  is_test: boolean
}

export type Line = {
  id: number
  name: string
  quantity: string
  unit: string
  price: string
  amount: string
  status: string
  status_label: string
  product: NameRef | null
  contractor: NameRef | null
  delivery?: string
  delivery_label?: string
}

export type Conflict = {
  assignment_id: number
  order_id: number
  order_number: string
  resource: string
  resource_label: string
  resource_name: string
  planned_start: string | null
  planned_end: string | null
}

export type Assignment = {
  id: number
  order: number
  order_number: string
  work_type: string
  assignee: Person | null
  crew: NameRef | null
  vehicle: NameRef | null
  contractor: NameRef | null
  place: NameRef | null
  planned_start: string | null
  planned_end: string | null
  actual_start: string | null
  actual_end: string | null
  status: string
  status_label: string
  kind?: string
  kind_label?: string
  accept_state?: string
  accept_state_label?: string
  sent_at?: string | null
  task_brief?: Record<string, unknown> | null
  comment: string
  overlap_acknowledged: boolean
  conflicts: Conflict[]
}

export type Payment = {
  id: number
  amount: string
  paid_on: string
  method: string
  method_label: string
  confirm_status: string
  confirm_label: string
  note: string
  awaiting_provider: boolean
  affects_balance: boolean
  reconciled: boolean
  reconciled_at: string | null
  reconciled_by: Person | null
  download_url: string | null
  created_by: Person | null
  confirmed_by: Person | null
  created_at: string
}

export type CrmDocument = {
  id: number
  doc_type: string
  number: string
  doc_date: string | null
  version: number
  download_url: string | null
  approval_status: string
  approval_label: string
  is_test: boolean
}

export type Task = {
  id: number
  title: string
  kind: string
  kind_label: string
  assignee: Person | null
  appeal: number | null
  appeal_number: string | null
  order: number | null
  order_number: string | null
  due_at: string | null
  status: string
  status_label: string
  is_test: boolean
}

export type HistoryItem = {
  id: number
  created_at: string
  actor_name: string
  field_label: string
  old_value: string
  new_value: string
}

export type OrderContactLink = {
  id: number
  role: string
  role_label: string
  contact: Contact
}

export type OrderListItem = {
  id: number
  number: string
  stage: string
  stage_label: string
  settlement_status: string | null
  settlement_label: string | null
  agreed_cost: string | null
  discount_amount?: string | null
  large_order?: boolean
  approval_state?: string
  approval_label?: string
  approval_note?: string
  customer_name: string
  deceased_name?: string
  lines_total?: string | null
  customer_phone?: string
  phone_withheld?: boolean
  phone_hidden?: boolean
  client_address?: string
  morgue?: NameRef | null
  burial_place?: NameRef | null
  belongings_delivery_at?: string | null
  farewell_departure_at?: string | null
  will_call_at?: string | null
  agent: Person | null
  planned_start: string | null
  is_test: boolean
  created_at: string
  appeal: { id: number; number: string } | null
}

export type OrderDetail = OrderListItem & {
  comment: string
  checked_out: boolean
  editing_open: boolean
  cancel_reason: string
  first_contact: string
  accepted_at: string | null
  accepted_by: Person | null
  cancellation_state: string
  cancellation_label: string
  cancellation_reason: string
  cancellation_requested_at: string | null
  cancellation_requested_by: Person | null
  direction: NameRef | null
  logistician: Person | null
  morgue: NameRef | null
  burial_place: NameRef | null
  burial_method?: string
  burial_label?: string
  origin_kind?: string
  pay_when?: string
  client_email?: string
  client_address?: string
  route?: string
  origin_label?: string
  pay_when_label?: string
  pay_coverage?: string
  pay_coverage_label?: string
  payment_made_label?: string | null
  related_order?: { id: number; number: string } | null
  belongings_delivery_at: string | null
  assembled_at?: string | null
  transport_marked_at?: string | null
  farewell_departure_at: string | null
  planned_place: NameRef | null
  planned_end: string | null
  actual_start: string | null
  actual_end: string | null
  deceased: Deceased | null
  lines: Line[]
  contacts: OrderContactLink[]
  assignments: Assignment[]
  payments: Payment[]
  documents: CrmDocument[]
  tasks: Task[]
  close_hints: {
    unfinished_assignments: Array<{ id: number; work_type: string; status: string; status_label: string }>
    settlement_status: string | null
    settlement_label: string | null
    act_attached: boolean
  }
  access: OrderAccess
  change_requests: ChangeRequest[]
  totals: {
    lines_total: string
    paid: string
    confirmed_payments: string
    recorded_payments: string
    remainder: string
  } | null
}

export type Dashboard = {
  permissions_enforced: boolean
  appeals: { new: number; unassigned: number; in_progress: number } | null
  orders_by_stage: Array<Choice & { count: number; query?: string }>
  tasks_open: number
  tasks_overdue: number
  assignments_today: Assignment[]
  overlap_count: number | null
  sources: Array<{ id: number; name: string; count: number }>
  totals: {
    lines_total: string
    paid: string
    remainder: string
    unreconciled_cash: string
    unreconciled_cash_count: number
    unreconciled_cashless: string
    unreconciled_cashless_count: number
    awaiting_provider_count: number
  } | null
  split_queue: Array<{ id: number; number: string; needs_goods: boolean; needs_transport: boolean }>
  cancellation_requests: Array<{ id: number; number: string; reason: string; requested_at: string | null }>
  change_requests: Array<{ id: number; order_id: number; number: string; text: string; author_name: string; created_at: string }>
  recent_changes: HistoryItem[]
  desk_orders?: DeskOrder[]
  agent_rating?: AgentRating[]
  agent_rating_average?: AgentRatingAverage
}

export type DeskOrder = {
  id: number
  number: string
  created_at: string
  address: string
  deceased_short: string
  stage: string
  stage_label: string
  tone: "red" | "yellow" | "green" | "dark" | "gray"
  agent_name: string
  dispatcher_name: string
  total: string
  paid?: string
}

export type AgentRating = {
  agent_id: number
  name: string
  tenure: string
  revenue: string
  average: string
  success: number
  small: number
  failed: number
  own: number
  total: number
  rate: number | null
  tone: "red" | "yellow" | "green" | "gray"
}

export type AgentRatingAverage = {
  revenue: string
  average: string
  success: string
  small: string
  failed: string
  own: string
  total: string
  rate: number | null
}

export type ChangeRequest = {
  id: number
  text: string
  state: string
  state_label: string
  author_name: string
  created_at: string
}

export type Notice = {
  id: number
  text: string
  order_id: number | null
  order_number: string
  created_at: string
  read: boolean
}

export type AutomationSetting = { code: string; title: string; hours: number | null; minutes: number | null }

export type CatalogItem = {
  id: number
  name: string
  is_test?: boolean
  address?: string
  plate?: string
  phone?: string
  note?: string
  unit?: string
  sku?: string
  image?: string
  default_price?: string | null
  section?: number | null
  group?: number | null
  options?: {
    colors?: string[]
    lengths?: string[]
    inscriptions?: string[]
    sizes?: Array<{ name: string; price: string }>
    heights?: Array<{ name: string; price: string }>
    description?: string
    crematorium?: boolean
  }
}

export type PlaceOption = { id: number; name: string; address?: string }

export type PlaceLists = { morgues: PlaceOption[]; cemeteries: PlaceOption[] }

export type LogisticsDeskOrder = {
  id: number
  number: string
  stage: string
  stage_label: string
  morgue: string
  agent_name: string
  needs_goods: boolean
  needs_transport: boolean
  belongings_delivery_at: string | null
  farewell_departure_at: string | null
}

export type LogisticsBoard = {
  desk?: {
    accept_limit_minutes: number | null
    new_orders: LogisticsDeskOrder[]
    control: Assignment[]
  }

  from: string
  to: string
  assignments: Assignment[]
  unscheduled: Assignment[]
  vehicles: Array<{ id: number; name: string; plate: string }>
  crews: NameRef[]
}
