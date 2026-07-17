import { DownloadOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Button, DatePicker, Pagination, Space, Table, Tag, Typography } from 'antd'
import dayjs from 'dayjs'
import { useState } from 'react'
import { api } from '../api'
import Chart from '../components/Chart'
import GlobalFilters from '../components/GlobalFilters'
import StatusSwatch from '../components/StatusSwatch'
import { getStatusColor } from '../components/statusPalette'
import { useFilters } from '../contexts/FiltersContext'

const colors = ['#A8C09F', '#A8C2D8', '#E7B89F', '#DFC98F', '#D5AAA2', '#C4CAC5']
const oneDecimal = (value: number | string | null) => value == null || value === '—' || Number.isNaN(Number(value)) ? (value || '—') : Number(value).toFixed(1)
const inTenThousands = (value: number | null | undefined) => Number(((value || 0) / 10_000).toFixed(2))
const SALEABLE_STATUS_ORDER = [
  ['stockout', '缺货'], ['warning', '预警'], ['healthy', '健康'], ['saturated', '饱和'],
  ['redundant', '冗余'], ['severe_redundant', '严重冗余'],
  ['no_recent_outbound', '无近期出库'], ['no_inventory_no_outbound', '无库存无出库'],
] as const

function OutboundPage() {
  const { filters } = useFilters()
  const [spuPage, setSpuPage] = useState(1)
  const { data, isLoading } = useQuery({ queryKey: ['outbound-analysis', filters], queryFn: async () => (await api.get('/analytics/outbound', { params: filters })).data })
  const allSpuRanking = data?.spu_ranking || []
  const pageSize = 10
  const currentSpuPage = Math.min(spuPage, Math.max(1, Math.ceil(allSpuRanking.length / pageSize)))
  const spuRanking = allSpuRanking.slice((currentSpuPage - 1) * pageSize, currentSpuPage * pageSize).reverse()
  const spuOption = {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (value: number) => `${Number(value).toLocaleString()} 万元` },
    grid: { left: 190, right: 118, top: 18, bottom: 42 },
    xAxis: { type: 'value', name: '出库货值（万元）', nameLocation: 'middle', nameGap: 30, splitLine: { lineStyle: { color: '#e7ebe5' } } },
    yAxis: { type: 'category', data: spuRanking.map((item: any) => item.spu_name), axisLabel: { width: 164, overflow: 'truncate' } },
    series: [{
      name: '出库货值', type: 'bar', data: spuRanking.map((item: any) => inTenThousands(item.value)), barMaxWidth: 18,
      label: { show: true, position: 'right', color: '#66736b', formatter: (params: { value: number }) => `${Number(params.value).toLocaleString()} 万元` },
      itemStyle: { color: colors[1], borderRadius: [0, 5, 5, 0] },
    }],
  }
  const warehouseRows = data?.warehouse_comparison || []
  const warehouseOption = {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { top: 0, data: ['出库量', '出库货值（万元）'] },
    grid: { top: 58, left: 62, right: 62, bottom: 94, containLabel: true },
    xAxis: { type: 'category', data: warehouseRows.map((item: any) => item.warehouse), axisTick: { alignWithLabel: true }, axisLabel: { interval: 0, rotate: 55, width: 110, overflow: 'truncate', margin: 12 } },
    yAxis: [{ type: 'value', name: '件' }, { type: 'value', name: '万元' }],
    series: [
      { name: '出库量', type: 'bar', yAxisIndex: 0, data: warehouseRows.map((item: any) => item.quantity), barMaxWidth: 22, itemStyle: { color: colors[0], borderRadius: [4, 4, 0, 0] } },
      { name: '出库货值（万元）', type: 'bar', yAxisIndex: 1, data: warehouseRows.map((item: any) => inTenThousands(item.value)), barMaxWidth: 22, itemStyle: { color: colors[1], borderRadius: [4, 4, 0, 0] } },
    ],
  }
  return <div className="page-stack"><GlobalFilters /><div className="analysis-grid"><section className="panel span-2"><div className="panel-heading"><Typography.Title level={5}>SPU出库货值榜单</Typography.Title><Pagination aria-label="SPU榜单分页" current={currentSpuPage} pageSize={pageSize} total={allSpuRanking.length} showSizeChanger={false} onChange={setSpuPage} /></div><Chart option={spuOption} hasData={Boolean(spuRanking.length)} height={430} /></section><section className="panel"><Typography.Title level={5}>各仓库出库量与货值</Typography.Title><Chart option={warehouseOption} hasData={Boolean(warehouseRows.length)} height={430} /></section></div><section className="panel"><div className="panel-heading"><Typography.Title level={5}>出库流水分析结果</Typography.Title><span>{isLoading ? '正在读取' : '按真实出库流水聚合'}</span></div><Table rowKey="warehouse" dataSource={warehouseRows} columns={[{ title: '仓库', dataIndex: 'warehouse' }, { title: '出库量', dataIndex: 'quantity' }, { title: '出库货值', dataIndex: 'value', render: (value) => `¥${Number(value).toLocaleString()}` }, { title: '出库货值占比', dataIndex: 'value_share', render: (value: number) => `${(Number(value || 0) * 100).toFixed(1)}%` }]} pagination={false} /></section></div>
}

function SaleablePage() {
  const { filters } = useFilters()
  const { data, isLoading } = useQuery({ queryKey: ['replenishment', filters], queryFn: async () => (await api.get('/analytics/replenishment', { params: { ...filters, cutoff: filters.end_date } })).data })
  const grouped = (data?.items || []).reduce((acc: Record<string, number>, item: any) => { acc[item.saleable_status] = (acc[item.saleable_status] || 0) + 1; return acc }, {})
  const statusItems = SALEABLE_STATUS_ORDER.map(([status, label]) => ({ status, label, count: grouped[status] || 0 }))
  const statusTotal = statusItems.reduce((sum, item) => sum + item.count, 0)
  const option = { tooltip: { trigger: 'item', formatter: '{b}<br/>{c} 个SKU（{d}%）' }, legend: { orient: 'vertical', right: 10, top: 'middle', data: statusItems.map((item) => item.label), icon: 'rect', itemWidth: 14, itemHeight: 14, itemGap: 10, formatter: (name: string) => { const item = statusItems.find((entry) => entry.label === name); return `${name} ${statusTotal && item ? (item.count / statusTotal * 100).toFixed(1) : '0.0'}%` } }, series: [{ type: 'pie', radius: ['48%', '72%'], center: ['35%', '50%'], label: { show: true, position: 'inside', color: '#425047', fontSize: 11, formatter: (params: { percent: number }) => params.percent > 0 ? `${params.percent.toFixed(1)}%` : '' }, data: statusItems.map((item) => ({ name: item.label, value: item.count, itemStyle: { color: getStatusColor(item.status, item.label) } })) }] }
  const columns = [
    { title: 'SKU编码', dataIndex: 'sku_code', fixed: 'left' as const, width: 130 }, { title: 'SKU名称', dataIndex: 'sku_name', width: 180, ellipsis: true },
    { title: '品类', dataIndex: 'category', width: 100 }, { title: '供应商', dataIndex: 'supplier_name', width: 160, ellipsis: true },
    { title: '在仓库存', dataIndex: 'on_hand_qty', width: 100 }, { title: '在途库存', dataIndex: 'in_transit_qty', width: 100 },
    { title: '日均15D', dataIndex: 'avg_15d', width: 100, render: oneDecimal }, { title: '日均30D', dataIndex: 'avg_30d', width: 100, render: oneDecimal },
    { title: '预测日均', dataIndex: 'predicted_daily', width: 110, render: oneDecimal }, { title: '当前可售天数', dataIndex: 'saleable_display', width: 120, render: oneDecimal },
    { title: '库存状态', dataIndex: 'saleable_status_label', width: 130, render: (text: string, row: any) => <StatusSwatch status={row.saleable_status} text={text} /> },
    { title: '取整单位', dataIndex: 'rounding_unit', width: 100 }, { title: '建议补货量', dataIndex: 'suggested_replenishment_qty', width: 120 },
    { title: '补货后可售天数', dataIndex: 'post_replenishment_saleable_days', width: 140, render: (value: number | null) => value == null ? '—' : Number(value).toFixed(1) },
    { title: '建议原因', dataIndex: 'suggestion_reason', width: 220, ellipsis: true },
  ]
  return <div className="page-stack"><GlobalFilters /><div className="analysis-grid"><section className="panel"><Typography.Title level={5}>可售天数状态分布</Typography.Title><Chart option={option} hasData={Boolean(data?.items?.length)} /></section><section className="panel span-2"><div className="analysis-copy"><Typography.Title level={4}>补货建议使用 V1.0 参数</Typography.Title><p>预测日均采用15D 60%与30D 40%加权；取整优先使用采购包装单位，其次品类最小补货量，最后MOQ。直发SKU和退市SKU按确认规则处理。</p><Button icon={<DownloadOutlined />}>导出补货建议</Button></div></section></div><section className="panel"><div className="panel-heading"><Typography.Title level={5}>补货建议明细</Typography.Title><span>共 {data?.total || 0} 个SKU</span></div><Table className="sticky-data-table" rowKey="sku_code" loading={isLoading} dataSource={data?.items || []} columns={columns} sticky={{ offsetHeader: 0, offsetScroll: 16 }} scroll={{ x: 1900, y: 'calc(100vh - 360px)' }} pagination={{ pageSize: 20 }} /></section></div>
}

function TurnoverPage() {
  const { filters } = useFilters()
  const { data, isLoading } = useQuery({ queryKey: ['turnover', filters], queryFn: async () => (await api.get('/data/summary', { params: { ...filters, page: 1, page_size: 200 } })).data })
  const stagnant = (data?.items || []).filter((item: any) => item.turnover_status === 'stagnant')
  const top = [...stagnant].sort((a, b) => Number(b.inventory_value) - Number(a.inventory_value)).slice(0, 20)
  const option = { tooltip: { trigger: 'axis' }, grid: { left: 105, right: 35, top: 20, bottom: 30 }, xAxis: { type: 'value' }, yAxis: { type: 'category', data: top.map((item: any) => item.sku_code) }, series: [{ type: 'bar', data: top.map((item: any) => item.inventory_value), itemStyle: { color: '#c85c54', borderRadius: [0, 4, 4, 0] } }] }
  return <div className="page-stack"><GlobalFilters /><div className="analysis-grid"><section className="panel span-2"><Typography.Title level={5}>SKU呆滞库存货值TOP20</Typography.Title><Chart option={option} hasData={top.length > 0} height={360} /></section><section className="panel"><Typography.Title level={5}>口径说明</Typography.Title><div className="definition-list"><p>期初、期末取当日或之前最近有效快照。</p><p>计算期天数包含开始与结束日期。</p><p>出库量为0时显示“/”，标记无动销。</p><p>直发SKU不参与周转与呆滞KPI。</p></div></section></div><section className="panel"><Typography.Title level={5}>呆滞库存明细</Typography.Title><Table rowKey="sku_code" loading={isLoading} dataSource={stagnant} columns={[{ title: 'SKU编码', dataIndex: 'sku_code' }, { title: 'SKU名称', dataIndex: 'sku_name' }, { title: '品类', dataIndex: 'category' }, { title: '周转天数', dataIndex: 'turnover_display' }, { title: '周转状态', dataIndex: 'turnover_status_label', render: (text: string, row: any) => <StatusSwatch status={row.turnover_status} text={text} /> }, { title: '库存货值', dataIndex: 'inventory_value', render: (value) => `¥${Number(value).toLocaleString()}` }]} pagination={{ pageSize: 20 }} /></section></div>
}

function ReorderPage() {
  const [endDate, setEndDate] = useState(() => dayjs().add(2, 'month').endOf('month'))
  const { data, isLoading, refetch } = useQuery({ queryKey: ['reorder', endDate.format('YYYY-MM-DD')], queryFn: async () => (await api.post('/analytics/reorder', { forecast_end_date: endDate.format('YYYY-MM-DD') })).data, enabled: false })
  const columns = [
    { title: 'SKU编码', dataIndex: 'sku_code', fixed: 'left' as const, width: 130 }, { title: 'SKU名称', dataIndex: 'sku_name', width: 180 },
    { title: '供应商', dataIndex: 'supplier_name', width: 160 }, { title: '生命周期', dataIndex: 'lifecycle', width: 120 },
    { title: '提前期', dataIndex: 'lead_time_days', width: 90 }, { title: 'MOQ', dataIndex: 'moq', width: 80 },
    { title: '在仓库存', dataIndex: 'on_hand_qty', width: 100 }, { title: '在途库存', dataIndex: 'in_transit_qty', width: 100 },
    { title: '未交订单', dataIndex: 'open_order_qty', width: 100 }, { title: '截止日期', dataIndex: 'forecast_end_date', width: 120 },
    { title: '剩余天数', dataIndex: 'remaining_days', width: 100 }, { title: '预测需求量', dataIndex: 'predicted_demand', width: 120, render: oneDecimal },
    { title: '建议补单量', dataIndex: 'suggested_reorder_qty', width: 120, render: (value: number | null) => value == null ? '—' : value },
    { title: '预计到货日期', dataIndex: 'expected_arrival_date', width: 130 }, { title: '风险', dataIndex: 'risk_level', width: 220, render: (text: string) => <Tag color={text === '正常' ? 'green' : 'orange'}>{text}</Tag> },
  ]
  return <div className="page-stack"><section className="panel reorder-controls"><div><Typography.Title level={5}>补单预测截止日期</Typography.Title><p>默认取运行月之后第二个月月末，可选择自定义日期。</p></div><Space><DatePicker value={endDate} onChange={(value) => value && setEndDate(value)} /><Button type="primary" icon={<PlayCircleOutlined />} onClick={() => refetch()} loading={isLoading}>运行补单模型</Button></Space></section><section className="panel"><div className="panel-heading"><Typography.Title level={5}>SKU补单建议明细</Typography.Title><span>季节系数乘预测需求后扣减库存覆盖</span></div><Table rowKey="sku_code" loading={isLoading} dataSource={data?.items || []} columns={columns} scroll={{ x: 1800 }} pagination={{ pageSize: 20 }} locale={{ emptyText: '请选择截止日期并运行补单模型' }} /></section></div>
}

export default function AnalysisPages({ page }: { page: 'outbound' | 'saleable' | 'turnover' | 'reorder' }) {
  if (page === 'outbound') return <OutboundPage />
  if (page === 'saleable') return <SaleablePage />
  if (page === 'turnover') return <TurnoverPage />
  return <ReorderPage />
}
