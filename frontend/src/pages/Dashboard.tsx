import { DatabaseOutlined, FieldTimeOutlined, PieChartOutlined, SafetyCertificateOutlined, SwapOutlined, WarningOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Space, Table, Typography } from 'antd'
import dayjs from 'dayjs'
import { api } from '../api'
import Chart from '../components/Chart'
import GlobalFilters from '../components/GlobalFilters'
import MetricCard from '../components/MetricCard'
import StatusSwatch from '../components/StatusSwatch'
import { getStatusColor } from '../components/statusPalette'
import { useFilters } from '../contexts/FiltersContext'
import type { DashboardData } from '../types'

const SALEABLE_STATUS_ORDER = [
  ['stockout', '缺货'], ['warning', '预警'], ['healthy', '健康'], ['saturated', '饱和'],
  ['redundant', '冗余'], ['severe_redundant', '严重冗余'],
  ['no_recent_outbound', '无近期出库'], ['no_inventory_no_outbound', '无库存无出库'],
] as const
const TURNOVER_STATUS_ORDER = [
  ['normal', '正常'], ['warning', '预警'], ['stagnant', '呆滞'], ['no_movement', '无动销库存'],
] as const

function orderedDistribution(items: DashboardData['saleable_distribution'], order: ReadonlyArray<readonly [string, string]>) {
  const byStatus = new Map(items.map((item) => [item.status, item]))
  return order.map(([status, label]) => byStatus.get(status) || { status, label, count: 0 })
}

export default function Dashboard() {
  const { filters } = useFilters()
  const { data, isLoading, error, refetch } = useQuery<DashboardData>({
    queryKey: ['dashboard', filters],
    queryFn: async () => (await api.get('/dashboard/overview', { params: filters })).data,
  })

  const lineOption = {
    tooltip: { trigger: 'axis' },
    legend: { top: 2, data: ['出库量（件）', '出库货值（万元）'] },
    grid: { left: 48, right: 52, top: 45, bottom: 30 },
    xAxis: { type: 'category', data: data?.outbound_trend.map((item) => dayjs(item.date).format('MM-DD')), boundaryGap: false, axisLine: { lineStyle: { color: '#d8d6cf' } } },
    yAxis: [{ type: 'value', name: '出库量（件）' }, { type: 'value', name: '货值（万元）' }],
    series: [
      { name: '出库量（件）', type: 'line', smooth: true, showSymbol: false, data: data?.outbound_trend.map((item) => item.outbound_qty), lineStyle: { color: '#A8C09F', width: 2 }, itemStyle: { color: '#A8C09F' } },
      { name: '出库货值（万元）', type: 'line', yAxisIndex: 1, smooth: true, showSymbol: false, data: data?.outbound_trend.map((item) => Number((item.outbound_value / 10_000).toFixed(2))), lineStyle: { color: '#A8C2D8', width: 2 }, itemStyle: { color: '#A8C2D8' } },
    ],
  }
  const benchmarkValue = (key: string, suffix = '') => data?.benchmarks?.[key] == null ? '—' : `${data.benchmarks[key]}${suffix}`
  const exceedsBenchmark = (key: string, direction: 'above' | 'below', percentage = false) => {
    const value = data?.metrics[key]?.value
    const benchmark = data?.benchmarks?.[key]
    if (value == null || benchmark == null || data?.metrics[key]?.status_code === 'data_insufficient') return false
    const comparable = percentage ? value * 100 : value
    return direction === 'above' ? comparable > benchmark : comparable < benchmark
  }
  const pieOption = (items: DashboardData['saleable_distribution']) => ({
    tooltip: { trigger: 'item', formatter: '{b}<br/>{c} 个SKU（{d}%）' },
    legend: { orient: 'vertical', right: 0, top: 'middle', data: items.map((item) => item.label), icon: 'rect', itemWidth: 14, itemHeight: 14, itemGap: 10, textStyle: { color: '#626b65' } },
    series: [{
      type: 'pie', radius: ['46%', '72%'], center: ['32%', '50%'], minAngle: 2,
      label: { show: false },
      data: items.map((item) => ({ name: item.label, value: item.count, itemStyle: { color: getStatusColor(item.status, item.label) } })),
    }],
  })

  const columns = [
    { title: 'SKU编码', dataIndex: 'sku_code', width: 140 },
    { title: 'SKU名称', dataIndex: 'sku_name', ellipsis: true },
    { title: '品类', dataIndex: 'category', width: 120 },
    { title: '预警类型', dataIndex: 'alert_type', width: 120 },
    { title: '当前状态', dataIndex: 'current_status', width: 130, render: (text: string) => <StatusSwatch text={text} /> },
    { title: '建议原因', dataIndex: 'reason', ellipsis: true },
  ]

  return (
    <div className="page-stack">
      <div className="page-meta">
        <Space separator={<span className="meta-divider" />}>
          <span>数据更新时间：{data?.updated_at ? dayjs(data.updated_at).format('YYYY-MM-DD HH:mm') : '—'}</span>
          <span>当前计算周期：{data ? `${data.period_start} 至 ${data.period_end}` : '—'}</span>
        </Space>
        <Button onClick={() => refetch()} loading={isLoading}>刷新</Button>
      </div>
      <GlobalFilters />
      {error ? <Alert type="error" showIcon title="无法读取看板数据" description="请检查后端服务和数据库连接。" /> : null}
      <section className="metric-grid">
        <MetricCard label="全仓库存周转天数" metric={data?.metrics.warehouse_turnover_days} icon={<SwapOutlined />} tone="sage" benchmark={{ target: `≤${benchmarkValue('warehouse_turnover_days', '天')}`, warning: exceedsBenchmark('warehouse_turnover_days', 'above') }} />
        <MetricCard label="渗透率" metric={data?.metrics.penetration_rate} icon={<SafetyCertificateOutlined />} tone="blue" benchmark={{ target: `≥${benchmarkValue('penetration_rate', '%')}`, warning: exceedsBenchmark('penetration_rate', 'below', true) }} />
        <MetricCard label="现货率" metric={data?.metrics.stock_rate} icon={<PieChartOutlined />} tone="blue" benchmark={{ target: `≥${benchmarkValue('stock_rate', '%')}`, warning: exceedsBenchmark('stock_rate', 'below', true) }} />
        <MetricCard label="库存货值" metric={data?.metrics.inventory_value} icon={<DatabaseOutlined />} tone="blue" />
        <MetricCard label="呆滞库存货值" metric={data?.metrics.stagnant_inventory_value} icon={<WarningOutlined />} tone="red" />
        <MetricCard label="呆滞占比" metric={data?.metrics.stagnant_ratio} icon={<FieldTimeOutlined />} tone="clay" benchmark={{ target: `≤${benchmarkValue('stagnant_ratio', '%')}`, warning: exceedsBenchmark('stagnant_ratio', 'above', true) }} />
      </section>
      <section className="dashboard-charts">
        <article className="panel chart-wide">
          <Typography.Title level={5}>每日出库趋势</Typography.Title>
          <Chart option={lineOption} hasData={Boolean(data?.outbound_trend.length)} height={290} />
        </article>
        <article className="panel">
          <Typography.Title level={5}>可售天数状态占比</Typography.Title>
          <Chart option={pieOption(orderedDistribution(data?.saleable_distribution || [], SALEABLE_STATUS_ORDER))} hasData={Boolean(data?.saleable_distribution.some((item) => item.count > 0))} height={290} />
        </article>
        <article className="panel">
          <Typography.Title level={5}>库存周转状态占比</Typography.Title>
          <Chart option={pieOption(orderedDistribution(data?.turnover_distribution || [], TURNOVER_STATUS_ORDER))} hasData={Boolean(data?.turnover_distribution.some((item) => item.count > 0))} height={290} />
        </article>
      </section>
      <section className="panel">
        <div className="panel-heading"><Typography.Title level={5}>经营预警SKU明细</Typography.Title><span>仅展示真实计算结果</span></div>
        <Table rowKey="sku_code" columns={columns} dataSource={data?.alerts || []} loading={isLoading} pagination={{ pageSize: 10, showSizeChanger: false }} scroll={{ x: 880 }} locale={{ emptyText: '当前计算周期内没有可展示的经营预警' }} />
      </section>
    </div>
  )
}
