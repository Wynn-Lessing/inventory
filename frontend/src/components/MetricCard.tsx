import type { ReactNode } from 'react'
import type { MetricValue } from '../types'

type Benchmark = { target: string; warning: boolean }

export default function MetricCard({ label, metric, icon, tone, benchmark }: { label: string; metric?: MetricValue; icon: ReactNode; tone: string; benchmark?: Benchmark }) {
  return (
    <article className={`metric-card tone-${tone} ${benchmark?.warning ? 'is-warning' : ''}`}>
      {benchmark?.warning ? <span className="metric-warning-badge">预警</span> : null}
      <div className="metric-heading">
        <div className="metric-icon">{icon}</div>
        <div className="metric-label">{label}</div>
      </div>
      <div className={`metric-value ${metric?.status_code === 'data_insufficient' ? 'insufficient' : ''}`}>{metric?.display_value || '—'}</div>
      {metric?.status_code === 'data_insufficient' ? <div className="metric-note">当前数据不足，暂无法计算</div> : <div className="metric-note">规则版本 {metric?.rule_version || 'V1.0'}</div>}
      {benchmark ? <div className="metric-benchmark" aria-label={`${label}目标值`}><div><span>目标值</span><strong>{benchmark.target}</strong></div></div> : null}
    </article>
  )
}
