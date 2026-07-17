export type MetricValue = {
  value: number | null
  display_value: string
  status_code: string
  rule_version: string
}

export type DashboardData = {
  updated_at: string | null
  period_start: string
  period_end: string
  metrics: Record<string, MetricValue>
  benchmarks: Record<string, number>
  outbound_trend: Array<{ date: string; outbound_qty: number; outbound_value: number }>
  saleable_distribution: Array<{ status: string; label: string; count: number }>
  turnover_distribution: Array<{ status: string; label: string; count: number }>
  alerts: Array<Record<string, string>>
}

export type Filters = {
  sku_code?: string
  sku_name?: string
  category?: string
  spu?: string
  supplier?: string
  lifecycle?: string
  product_level?: string
  inventory_strategy?: string
  saleable_status?: string
  turnover_status?: string
  warehouse?: string
  start_date: string
  end_date: string
}

export type PageData<T> = { items: T[]; total: number; page: number; page_size: number }
