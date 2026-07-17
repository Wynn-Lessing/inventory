import { getStatusColor, getStatusTextColor } from './statusPalette'

export default function StatusSwatch({ status, text }: { status?: string; text: string }) {
  return (
    <span className="status-swatch" style={{ backgroundColor: getStatusColor(status, text), color: getStatusTextColor(status, text) }}>{text}</span>
  )
}
