/** 展示格式化工具：金额（Decimal 字符串）与日期时间 */

/** 将后端 Decimal 字符串格式化为 ¥1,234.50 */
export function formatMoney(value: string | number): string {
  if (typeof value === 'string' && value.trim() === '') return '-'
  const num = typeof value === 'number' ? value : Number(value)
  if (Number.isNaN(num)) return '-'
  return `¥${num.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

/** 格式化 ISO 时间为 YYYY-MM-DD HH:mm */
export function formatDateTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** 千分位整数（曝光/点击） */
export function formatCount(value: number): string {
  return value.toLocaleString('zh-CN')
}
