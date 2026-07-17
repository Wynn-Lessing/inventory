import { DownloadOutlined, SearchOutlined, SettingOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Button, Input, Space, Table, Typography } from 'antd'
import { useDeferredValue, useState } from 'react'
import { api } from '../api'
import GlobalFilters from '../components/GlobalFilters'
import StatusSwatch from '../components/StatusSwatch'
import { useFilters } from '../contexts/FiltersContext'

export default function DataSummary() {
  const { filters } = useFilters()
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [keyword, setKeyword] = useState('')
  const deferredKeyword = useDeferredValue(keyword)
  const { data, isLoading } = useQuery({
    queryKey: ['data-summary', filters, page, pageSize, deferredKeyword],
    queryFn: async () => (await api.get('/data/summary', { params: { ...filters, page, page_size: pageSize, keyword: deferredKeyword || undefined } })).data,
  })
  const number = (value: number | null) => value == null ? '—' : Number(value).toLocaleString('zh-CN', { maximumFractionDigits: 2 })
  const oneDecimal = (value: number | string | null) => value == null || value === '—' || Number.isNaN(Number(value)) ? (value || '—') : Number(value).toFixed(1)
  const columns = [
    { title: 'SKU编码', dataIndex: 'sku_code', fixed: 'left' as const, width: 130 },
    { title: 'SKU名称', dataIndex: 'sku_name', fixed: 'left' as const, width: 180, ellipsis: true },
    { title: 'SPU名称', dataIndex: 'spu_name', width: 160, ellipsis: true },
    { title: '产品品类', dataIndex: 'category', width: 110 },
    { title: '供应商', dataIndex: 'supplier_name', width: 160, ellipsis: true },
    { title: '库存策略', dataIndex: 'inventory_strategy', width: 100 },
    { title: '生命周期', dataIndex: 'lifecycle', width: 120 },
    { title: '在仓库存', dataIndex: 'on_hand_qty', width: 110, render: number, sorter: true },
    { title: '在途库存', dataIndex: 'in_transit_qty', width: 110, render: number },
    { title: '未交订单', dataIndex: 'open_order_qty', width: 110, render: number },
    { title: '可售天数', dataIndex: 'saleable_display', width: 120, render: oneDecimal },
    { title: '可售状态', dataIndex: 'saleable_status_label', width: 130, render: (text: string, row: any) => <StatusSwatch status={row.saleable_status} text={text} /> },
    { title: '日均出库15D', dataIndex: 'avg_15d', width: 130, render: oneDecimal },
    { title: '日均出库30D', dataIndex: 'avg_30d', width: 130, render: oneDecimal },
    { title: '周转天数', dataIndex: 'turnover_display', width: 110, render: oneDecimal },
    { title: '周转状态', dataIndex: 'turnover_status_label', width: 130, render: (text: string, row: any) => <StatusSwatch status={row.turnover_status} text={text} /> },
    { title: '计算期出库量', dataIndex: 'period_outbound_qty', width: 130, render: number },
    { title: '库存货值', dataIndex: 'inventory_value', width: 130, render: (value: number) => value == null ? '—' : `¥${number(value)}` },
  ]
  return (
    <div className="page-stack">
      <GlobalFilters />
      <section className="panel">
        <div className="table-toolbar">
          <div><Typography.Title level={5}>SKU数据明细</Typography.Title><span>共 {data?.total || 0} 条真实记录</span></div>
          <Space>
            <Input allowClear prefix={<SearchOutlined />} placeholder="搜索SKU/SPU" value={keyword} onChange={(event) => { setKeyword(event.target.value); setPage(1) }} />
            <Button icon={<SettingOutlined />}>列设置</Button>
            <Button icon={<DownloadOutlined />}>导出Excel</Button>
          </Space>
        </div>
        <Table className="sticky-data-table" rowKey="sku_code" columns={columns} dataSource={data?.items || []} loading={isLoading} sticky={{ offsetHeader: 0, offsetScroll: 16 }} scroll={{ x: 2250, y: 'calc(100vh - 360px)' }} pagination={{ current: page, pageSize, total: data?.total || 0, showSizeChanger: true, showTotal: (total) => `共 ${total} 条`, onChange: (next, size) => { setPage(next); setPageSize(size) } }} />
      </section>
    </div>
  )
}
