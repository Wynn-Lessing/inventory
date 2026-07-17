import { DownloadOutlined, EditOutlined, ExportOutlined, SearchOutlined } from '@ant-design/icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { App as AntdApp, Button, Form, Input, InputNumber, Modal, Select, Space, Table, Tabs, Tag, Typography } from 'antd'
import { useState } from 'react'
import { api, download } from '../api'

function MaintenancePage() {
  const { message } = AntdApp.useApp()
  const [page, setPage] = useState(1)
  const [keyword, setKeyword] = useState('')
  const [editing, setEditing] = useState<any>(null)
  const [form] = Form.useForm()
  const client = useQueryClient()
  const { data, isLoading } = useQuery({ queryKey: ['maintenance-inventory', page, keyword], queryFn: async () => (await api.get('/maintenance/inventory', { params: { page, page_size: 20, keyword: keyword || undefined } })).data })
  async function save() {
    try {
      const values = await form.validateFields()
      await api.patch(`/maintenance/inventory/${editing.id}`, values)
      message.success('库存记录已修改并写入审计日志')
      setEditing(null)
      client.invalidateQueries({ queryKey: ['maintenance-inventory'] })
    } catch (error: any) {
      if (error?.errorFields) return
      message.error(error.response?.data?.detail || '修改失败')
    }
  }
  const columns = [
    { title: 'SKU编码', dataIndex: 'sku_code' }, { title: '仓库', dataIndex: 'warehouse' }, { title: '快照日期', dataIndex: 'snapshot_date' },
    { title: '在仓库存', dataIndex: 'on_hand_qty' }, { title: '上传批次ID', dataIndex: 'source_batch_id', ellipsis: true },
    { title: '操作', render: (_: unknown, row: any) => <Button type="text" icon={<EditOutlined />} onClick={() => { setEditing(row); form.setFieldsValue({ on_hand_qty: row.on_hand_qty, reason: '' }) }}>修改</Button> },
  ]
  return <div className="page-stack"><section className="panel"><div className="table-toolbar"><div><Typography.Title level={5}>库存快照维护</Typography.Title><span>修改必须填写原因并保留前后值</span></div><Input allowClear prefix={<SearchOutlined />} value={keyword} onChange={(event) => { setKeyword(event.target.value); setPage(1) }} placeholder="搜索SKU或仓库" /></div><Table rowKey="id" loading={isLoading} dataSource={data?.items || []} columns={columns} pagination={{ current: page, pageSize: 20, total: data?.total || 0, onChange: setPage }} /></section><Modal title="修改库存快照" open={Boolean(editing)} onCancel={() => setEditing(null)} onOk={save} okText="保存并记录审计"><Form layout="vertical" form={form}><Form.Item label="在仓库存" name="on_hand_qty" rules={[{ required: true }]}><InputNumber min={0} precision={4} style={{ width: '100%' }} /></Form.Item><Form.Item label="修改原因" name="reason" rules={[{ required: true, min: 2, message: '请输入至少2个字的修改原因' }]}><Input.TextArea rows={4} /></Form.Item></Form></Modal></div>
}

function AuditPage() {
  const [page, setPage] = useState(1)
  const { data, isLoading } = useQuery({ queryKey: ['audit-logs', page], queryFn: async () => (await api.get('/audit-logs', { params: { page, page_size: 20 } })).data })
  const columns = [
    { title: '数据表', dataIndex: 'table_name', width: 160 }, { title: '数据主键', dataIndex: 'record_key', width: 220, ellipsis: true },
    { title: '修改字段', dataIndex: 'field_name', width: 140 }, { title: '修改前', dataIndex: 'old_value', width: 140, ellipsis: true },
    { title: '修改后', dataIndex: 'new_value', width: 140, ellipsis: true }, { title: '修改人', dataIndex: 'operator_name', width: 120 },
    { title: '修改原因', dataIndex: 'reason', width: 220, ellipsis: true }, { title: '操作类型', dataIndex: 'operation_type', width: 110 },
    { title: '上传批次号', dataIndex: 'upload_batch_no', width: 210 }, { title: '修改时间', dataIndex: 'operated_at', width: 180, render: (value: string) => value?.replace('T', ' ').slice(0, 19) },
  ]
  return <section className="panel"><div className="panel-heading"><Typography.Title level={5}>修改记录与审计留痕</Typography.Title><span>审计记录不可从业务页面删除</span></div><Table rowKey="id" loading={isLoading} dataSource={data?.items || []} columns={columns} scroll={{ x: 1700 }} pagination={{ current: page, pageSize: 20, total: data?.total || 0, onChange: setPage }} /></section>
}

function ExportPage() {
  const { message } = AntdApp.useApp()
  const client = useQueryClient()
  const [type, setType] = useState('replenishment')
  const { data, isLoading } = useQuery({ queryKey: ['export-jobs'], queryFn: async () => (await api.get('/exports')).data, refetchInterval: 3000 })
  async function create() {
    try {
      await api.post('/exports', { export_type: type, filters: {} })
      message.success('后台导出任务已创建')
      client.invalidateQueries({ queryKey: ['export-jobs'] })
    } catch (error: any) { message.error(error.response?.data?.detail || '创建导出失败') }
  }
  const statusColor: Record<string, string> = { pending: 'default', processing: 'blue', completed: 'green', failed: 'red' }
  return <div className="page-stack"><section className="panel export-create"><div><Typography.Title level={5}>创建后台导出任务</Typography.Title><p>大文件在后台生成，页面可持续查看任务进度。</p></div><Space><Select value={type} onChange={setType} options={[{ value: 'replenishment', label: '补货建议' }, { value: 'reorder', label: '补单建议' }]} /><Button type="primary" icon={<ExportOutlined />} onClick={create}>创建导出</Button></Space></section><section className="panel"><Typography.Title level={5}>导出任务</Typography.Title><Table rowKey="id" loading={isLoading} dataSource={data?.items || []} columns={[{ title: '任务ID', dataIndex: 'id', ellipsis: true }, { title: '导出类型', dataIndex: 'export_type' }, { title: '状态', dataIndex: 'status', render: (value: string) => <Tag color={statusColor[value]}>{value}</Tag> }, { title: '创建时间', dataIndex: 'created_at', render: (value: string) => value?.replace('T', ' ').slice(0, 19) }, { title: '失败原因', dataIndex: 'error_message', ellipsis: true }, { title: '操作', render: (_: unknown, row: any) => <Button type="text" disabled={row.status !== 'completed'} icon={<DownloadOutlined />} onClick={() => download(`/exports/${row.id}/download`, `${row.export_type}-${row.id}.xlsx`)}>下载</Button> }]} pagination={false} /></section></div>
}

function ParametersPage() {
  const { message } = AntdApp.useApp()
  const [editing, setEditing] = useState<any>(null)
  const [form] = Form.useForm()
  const client = useQueryClient()
  const { data, isLoading } = useQuery({ queryKey: ['parameters'], queryFn: async () => (await api.get('/parameters')).data })
  async function save() {
    try {
      const values = await form.validateFields()
      await api.patch(`/parameters/${editing.id}`, values)
      message.success('参数已更新，后续计算将读取新值')
      setEditing(null)
      client.invalidateQueries({ queryKey: ['parameters'] })
    } catch (error: any) {
      if (error?.errorFields) return
      message.error(error.response?.data?.detail || '参数更新失败')
    }
  }
  const parameterColumns = [
    { title: '版本', dataIndex: 'version', width: 90 }, { title: '参数键', dataIndex: 'key', width: 240 }, { title: '参数值', dataIndex: 'value', width: 100 },
    { title: '单位', dataIndex: 'unit', width: 100 }, { title: '适用范围', dataIndex: 'scope', width: 180 }, { title: '说明', dataIndex: 'description' },
    { title: '操作', width: 90, render: (_: unknown, row: any) => <Button type="text" icon={<EditOutlined />} onClick={() => { setEditing(row); form.setFieldsValue({ value: row.value, reason: '' }) }}>修改</Button> },
  ]
  const metricColumns = [{ title: '指标编码', dataIndex: 'code', width: 210 }, { title: '指标名称', dataIndex: 'name', width: 160 }, { title: '结构化公式', dataIndex: 'expression' }, { title: '零值处理', dataIndex: 'zero_policy', width: 220 }, { title: '来源', dataIndex: 'source_reference', width: 200 }]
  const statusColumns = [{ title: '规则组', dataIndex: 'group_code' }, { title: '状态', dataIndex: 'label' }, { title: '下限', dataIndex: 'lower_bound' }, { title: '包含下限', dataIndex: 'lower_inclusive', render: (value: boolean) => value ? '是' : '否' }, { title: '上限', dataIndex: 'upper_bound' }, { title: '包含上限', dataIndex: 'upper_inclusive', render: (value: boolean) => value ? '是' : '否' }, { title: '颜色', dataIndex: 'color', render: (value: string) => <Space><span className="color-swatch" style={{ background: value }} />{value}</Space> }]
  return <div className="page-stack"><section className="panel"><div className="panel-heading"><Typography.Title level={5}>规则与参数配置</Typography.Title><span>来源：定义表.xlsx · 当前版本 V1.0</span></div><Tabs items={[{ key: 'params', label: '参数配置', children: <Table rowKey="id" loading={isLoading} dataSource={data?.parameters || []} columns={parameterColumns} pagination={false} scroll={{ x: 1000 }} /> }, { key: 'metrics', label: '指标公式', children: <Table rowKey="id" loading={isLoading} dataSource={data?.metrics || []} columns={metricColumns} pagination={false} scroll={{ x: 1200 }} /> }, { key: 'status', label: '状态规则', children: <Table rowKey="id" loading={isLoading} dataSource={data?.statuses || []} columns={statusColumns} pagination={false} /> }]} /></section><Modal title="修改规则参数" open={Boolean(editing)} onCancel={() => setEditing(null)} onOk={save} okText="保存参数"><Form form={form} layout="vertical"><Form.Item label="参数值" name="value" rules={[{ required: true }]}><Input /></Form.Item><Form.Item label="修改原因" name="reason" rules={[{ required: true, min: 2 }]}><Input.TextArea rows={4} /></Form.Item></Form></Modal></div>
}

export default function AdminPages({ page }: { page: 'maintenance' | 'audit' | 'exports' | 'parameters' }) {
  if (page === 'maintenance') return <MaintenancePage />
  if (page === 'audit') return <AuditPage />
  if (page === 'exports') return <ExportPage />
  return <ParametersPage />
}
