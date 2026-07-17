import { Empty } from 'antd'
import ReactEChartsCore from 'echarts-for-react/lib/core'
import * as echarts from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import { DataZoomComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([BarChart, LineChart, PieChart, DataZoomComponent, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

export default function Chart({ option, hasData, height = 280 }: { option: object; hasData: boolean; height?: number }) {
  if (!hasData) return <div className="chart-empty" style={{ height }}><Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前筛选条件下暂无数据" /></div>
  return <ReactEChartsCore echarts={echarts} option={option} style={{ height }} notMerge lazyUpdate />
}
