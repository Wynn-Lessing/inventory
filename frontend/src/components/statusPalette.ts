const STATUS_COLORS: Record<string, string> = {
  stockout: '#E9A8A2',
  warning: '#F1C39C',
  healthy: '#B8D2B3',
  saturated: '#B9CEE0',
  redundant: '#E7D49A',
  severe_redundant: '#D8AAA0',
  normal: '#B8D2B3',
  stagnant: '#E9A8A2',
  exception: '#D5D9D5',
  no_movement: '#D5D9D5',
}

const STATUS_TEXT_COLORS: Record<string, string> = {
  stockout: '#713E3A',
  warning: '#754D2B',
  healthy: '#3F6043',
  saturated: '#3F5C73',
  redundant: '#685A2E',
  severe_redundant: '#6E403A',
  normal: '#3F6043',
  stagnant: '#713E3A',
  exception: '#565D58',
  no_movement: '#565D58',
}

const LABEL_STATUS: Record<string, string> = {
  缺货: 'stockout',
  预警: 'warning',
  健康: 'healthy',
  饱和: 'saturated',
  冗余: 'redundant',
  严重冗余: 'severe_redundant',
  正常: 'normal',
  呆滞: 'stagnant',
  异常值: 'exception',
  无动销: 'no_movement',
}

export function getStatusColor(status?: string, label?: string) {
  return STATUS_COLORS[status || LABEL_STATUS[label || '']] || STATUS_COLORS.exception
}

export function getStatusTextColor(status?: string, label?: string) {
  return STATUS_TEXT_COLORS[status || LABEL_STATUS[label || '']] || STATUS_TEXT_COLORS.exception
}
