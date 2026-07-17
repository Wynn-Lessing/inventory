import { ReloadOutlined, SearchOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Button, DatePicker, Select } from 'antd'
import dayjs from 'dayjs'
import { useState } from 'react'
import { api } from '../api'
import { useFilters } from '../contexts/FiltersContext'
import type { Filters } from '../types'

const { RangePicker } = DatePicker

export default function GlobalFilters({ compact = false }: { compact?: boolean }) {
  const { filters, setFilters } = useFilters()
  const [draft, setDraft] = useState<Filters>(filters)
  const { data } = useQuery({
    queryKey: ['filter-metadata'],
    queryFn: async () => (await api.get('/metadata/filters')).data,
  })
  const options = (values: string[] | undefined) => values?.map((value) => ({ value, label: value })) || []

  function reset() {
    const value = { start_date: dayjs().subtract(29, 'day').format('YYYY-MM-DD'), end_date: dayjs().format('YYYY-MM-DD') }
    setDraft(value)
    setFilters(value)
  }

  return (
    <section className={`global-filters ${compact ? 'compact' : ''}`} aria-label="全局筛选器">
      <Select allowClear showSearch optionFilterProp="label" placeholder="SKU编码索引" value={draft.sku_code} options={options(data?.sku_codes)} onChange={(value) => setDraft({ ...draft, sku_code: value })} />
      <Select allowClear showSearch optionFilterProp="label" placeholder="SKU名称索引" value={draft.sku_name} options={options(data?.sku_names)} onChange={(value) => setDraft({ ...draft, sku_name: value })} />
      <Select allowClear placeholder="产品品类" value={draft.category} options={options(data?.categories)} onChange={(value) => setDraft({ ...draft, category: value })} />
      <Select allowClear showSearch placeholder="SPU" value={draft.spu} options={options(data?.spus)} onChange={(value) => setDraft({ ...draft, spu: value })} />
      <Select allowClear showSearch placeholder="供应商" value={draft.supplier} options={options(data?.suppliers)} onChange={(value) => setDraft({ ...draft, supplier: value })} />
      <Select allowClear placeholder="生命周期" value={draft.lifecycle} options={options(data?.lifecycles)} onChange={(value) => setDraft({ ...draft, lifecycle: value })} />
      <Select allowClear placeholder="库存状态" value={draft.saleable_status} options={data?.inventory_statuses || []} onChange={(value) => setDraft({ ...draft, saleable_status: value })} />
      <Select allowClear placeholder="仓库" value={draft.warehouse} options={options(data?.warehouses)} onChange={(value) => setDraft({ ...draft, warehouse: value })} />
      <RangePicker
        className="filter-date-range"
        value={[dayjs(draft.start_date), dayjs(draft.end_date)]}
        onChange={(dates) => dates && setDraft({ ...draft, start_date: dates[0]!.format('YYYY-MM-DD'), end_date: dates[1]!.format('YYYY-MM-DD') })}
      />
      <Button icon={<ReloadOutlined />} onClick={reset}>重置</Button>
      <Button type="primary" icon={<SearchOutlined />} onClick={() => setFilters(draft)}>查询</Button>
    </section>
  )
}
