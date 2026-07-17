import { CloudUploadOutlined, DeleteOutlined, DownloadOutlined, EyeOutlined, FileExcelOutlined, RollbackOutlined } from '@ant-design/icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { App as AntdApp, Button, Checkbox, Drawer, Input, Popconfirm, Progress, Select, Space, Steps, Table, Tag, Typography, Upload } from 'antd'
import type { UploadProps } from 'antd'
import { useState } from 'react'
import { api, download } from '../api'

const { Dragger } = Upload
const dataTypes = [
  ['product', '产品基础信息'], ['monthly_gmv', '月度GMV'], ['inventory_snapshot', '库存快照'],
  ['in_transit', '在途库存'], ['outbound', '每日出库流水'], ['annual_gmv_target', '年度GMV目标'], ['definition', '定义表'],
].map(([value, label]) => ({ value, label }))
const statusMap: Record<string, { text: string; color: string }> = {
  pending: { text: '等待处理', color: 'default' }, processing: { text: '处理中', color: 'blue' },
  completed: { text: '已完成', color: 'green' }, completed_with_errors: { text: '部分失败', color: 'orange' },
  failed: { text: '失败', color: 'red' }, rolled_back: { text: '已回滚', color: 'default' },
}

export default function DataUpload() {
  const { message } = AntdApp.useApp()
  const [datasetType, setDatasetType] = useState('product')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [rollbackReason, setRollbackReason] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const { data, isLoading } = useQuery({ queryKey: ['upload-batches'], queryFn: async () => (await api.get('/uploads')).data, refetchInterval: 3000 })
  const { data: detail } = useQuery({ queryKey: ['upload-detail', selectedId], queryFn: async () => (await api.get(`/uploads/${selectedId}`)).data, enabled: Boolean(selectedId), refetchInterval: selectedId ? 3000 : false })

  const upload: UploadProps['customRequest'] = async (options) => {
    const form = new FormData()
    form.append('dataset_type', datasetType)
    form.append('file', options.file as Blob)
    try {
      const response = await api.post('/uploads', form)
      message.success(`已创建批次 ${response.data.batch_no}`)
      options.onSuccess?.(response.data)
      setSelectedId(response.data.id)
      queryClient.invalidateQueries({ queryKey: ['upload-batches'] })
    } catch (error: any) {
      const reason = error.response?.data?.detail || '上传失败'
      message.error(reason)
      options.onError?.(new Error(reason))
    }
  }

  async function rollback() {
    if (!selectedId || !confirmed || rollbackReason.trim().length < 2) return
    const form = new FormData()
    form.append('reason', rollbackReason)
    try {
      await api.post(`/uploads/${selectedId}/rollback`, form)
      message.success('批次已回滚，原始上传记录和审计日志继续保留')
      setConfirmed(false)
      setRollbackReason('')
      queryClient.invalidateQueries({ queryKey: ['upload-batches'] })
      queryClient.invalidateQueries({ queryKey: ['upload-detail', selectedId] })
    } catch (error: any) {
      message.error(error.response?.data?.detail || '回滚失败')
    }
  }

  async function deleteBatch(row: any) {
    setDeletingId(row.id)
    try {
      await api.delete(`/uploads/${row.id}`, { params: { reason: '管理员在数据上传页面删除批次' } })
      message.success(`批次 ${row.batch_no} 已删除，审计记录已保留`)
      if (selectedId === row.id) setSelectedId(null)
      await queryClient.invalidateQueries({ queryKey: ['upload-batches'] })
    } catch (error: any) {
      message.error(error.response?.data?.detail || '删除失败')
    } finally {
      setDeletingId(null)
    }
  }

  const columns = [
    { title: '批次号', dataIndex: 'batch_no', width: 210 }, { title: '数据类型', dataIndex: 'dataset_type', width: 140, render: (value: string) => dataTypes.find((item) => item.value === value)?.label || value },
    { title: '文件名', dataIndex: 'filename', ellipsis: true }, { title: '状态', dataIndex: 'status', width: 110, render: (value: string) => <Tag color={statusMap[value]?.color}>{statusMap[value]?.text || value}</Tag> },
    { title: '成功行数', dataIndex: 'success_rows', width: 100 }, { title: '失败行数', dataIndex: 'failed_rows', width: 100 }, { title: '重复行数', dataIndex: 'duplicate_rows', width: 100 },
    { title: '上传时间', dataIndex: 'created_at', width: 180, render: (value: string) => value?.replace('T', ' ').slice(0, 19) },
    { title: '操作', key: 'actions', width: 170, fixed: 'right' as const, render: (_: unknown, row: any) => <Space size={2}><Button type="text" icon={<EyeOutlined />} onClick={() => setSelectedId(row.id)}>详情</Button>{!['pending', 'processing'].includes(row.status) ? <Popconfirm title="删除上传批次" description="将撤销该批次业务数据并从列表移除，审计记录仍会保留。" okText="确认删除" cancelText="取消" okButtonProps={{ danger: true }} onConfirm={() => deleteBatch(row)}><Button type="text" danger icon={<DeleteOutlined />} loading={deletingId === row.id}>删除</Button></Popconfirm> : null}</Space> },
  ]
  const totalProcessed = (detail?.success_rows || 0) + (detail?.failed_rows || 0) + (detail?.duplicate_rows || 0)
  const percent = detail?.total_rows ? Math.round(totalProcessed / detail.total_rows * 100) : (detail?.status === 'completed' ? 100 : 0)

  return (
    <div className="page-stack">
      <section className="panel upload-workspace">
        <div className="upload-controls">
          <label>选择数据类型</label>
          <Select value={datasetType} options={dataTypes} onChange={setDatasetType} />
          <Button icon={<DownloadOutlined />} onClick={() => download(`/templates/${datasetType}`, `${dataTypes.find((item) => item.value === datasetType)?.label || datasetType}模板.xlsx`)}>下载模板</Button>
        </div>
        <Dragger customRequest={upload} accept=".xlsx,.xlsm" maxCount={1} showUploadList={false}>
          <p className="ant-upload-drag-icon"><CloudUploadOutlined /></p>
          <p className="ant-upload-text">将Excel文件拖到此处，或点击选择文件</p>
          <p className="ant-upload-hint">上传后异步执行字段、格式、空值、重复和日期校验</p>
        </Dragger>
        <div className="validation-rail">
          {['字段校验', '格式校验', '空值校验', '重复校验', '日期校验'].map((label) => <div key={label}><FileExcelOutlined /><strong>{label}</strong><span>按模板与业务键检查</span></div>)}
        </div>
      </section>
      <section className="panel">
        <div className="panel-heading"><Typography.Title level={5}>上传批次记录</Typography.Title><span>批次状态每3秒自动更新</span></div>
        <Table rowKey="id" columns={columns} dataSource={data?.items || []} loading={isLoading} scroll={{ x: 1200 }} pagination={{ pageSize: 20 }} />
      </section>
      <Drawer title="批次详情" size={430} open={Boolean(selectedId)} onClose={() => setSelectedId(null)}>
        {detail ? <div className="batch-detail">
          <dl><dt>批次号</dt><dd>{detail.batch_no}</dd><dt>数据类型</dt><dd>{dataTypes.find((item) => item.value === detail.dataset_type)?.label}</dd><dt>文件名</dt><dd>{detail.filename}</dd></dl>
          <Steps size="small" current={detail.status === 'pending' ? 0 : detail.status === 'processing' ? 1 : 2} items={[{ title: '文件接收' }, { title: '校验入库' }, { title: '完成' }]} />
          <div className="detail-section"><Typography.Title level={5}>处理进度</Typography.Title><Progress percent={percent} status={detail.status === 'failed' ? 'exception' : detail.status === 'processing' ? 'active' : 'normal'} /></div>
          <div className="batch-counts"><div><span>成功</span><strong>{detail.success_rows}</strong></div><div><span>失败</span><strong>{detail.failed_rows}</strong></div><div><span>重复</span><strong>{detail.duplicate_rows}</strong></div></div>
          <div className="detail-section"><div className="panel-heading"><Typography.Title level={5}>异常原因</Typography.Title>{detail.failed_rows + detail.duplicate_rows > 0 ? <Button size="small" icon={<DownloadOutlined />} onClick={() => download(`/uploads/${detail.id}/errors.xlsx`, `${detail.batch_no}-错误明细.xlsx`)}>错误文件</Button> : null}</div>
            <Table size="small" rowKey={(row: any) => `${row.row_number}-${row.reason}`} dataSource={detail.errors || []} columns={[{ title: '行', dataIndex: 'row_number', width: 56 }, { title: '列', dataIndex: 'column_name', width: 90 }, { title: '原因', dataIndex: 'reason' }]} pagination={false} locale={{ emptyText: '没有异常记录' }} />
          </div>
          {!detail.rolled_back_at && ['completed', 'completed_with_errors'].includes(detail.status) ? <div className="rollback-box"><Typography.Title level={5}>回滚批次</Typography.Title><p>回滚撤销标准层数据，但原始上传和审计记录不会删除。</p><Input.TextArea value={rollbackReason} onChange={(event) => setRollbackReason(event.target.value)} placeholder="请输入回滚原因" rows={3} /><Checkbox checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)}>我已确认回滚影响且操作不可撤销</Checkbox><Button danger icon={<RollbackOutlined />} disabled={!confirmed || rollbackReason.trim().length < 2} onClick={rollback}>回滚批次</Button></div> : null}
        </div> : null}
      </Drawer>
    </div>
  )
}
