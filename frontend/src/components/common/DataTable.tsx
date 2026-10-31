import { useState, useMemo, useCallback } from 'react'
import { Table, Input, DatePicker, Space, Button, Empty } from 'antd'
import type { ColumnsType, TableProps } from 'antd/es/table'
import type { FilterValue, SorterResult } from 'antd/es/table/interface'
import { SearchOutlined, ReloadOutlined, FilterOutlined } from '@ant-design/icons'
import type { Dayjs } from 'dayjs'
import dayjs from 'dayjs'

export type ColumnFilterType = 'text' | 'select' | 'dateRange'

export interface DataTableColumn<T> {
  key?: string
  title: string
  dataIndex?: keyof T | string
  width?: number
  align?: 'left' | 'center' | 'right'
  fixed?: 'left' | 'right' | boolean
  sorter?: boolean | ((a: T, b: T) => number)
  filterType?: ColumnFilterType
  filterOptions?: { label: string; value: string | number }[]
  filters?: { text: string; value: string | number | boolean }[]
  onFilter?: (value: unknown, record: T) => boolean
  defaultSortOrder?: 'ascend' | 'descend' | null
  render?: (value: any, record: T, index: number) => React.ReactNode
  ellipsis?: boolean
}

export interface DataTableProps<T extends object> extends Omit<TableProps<T>, 'columns' | 'dataSource'> {
  columns: DataTableColumn<T>[]
  data?: T[]
  dataSource?: T[]
  loading?: boolean
  rowKey?: keyof T | string
  enableSorting?: boolean
  enableFiltering?: boolean
  enablePagination?: boolean
  pageSize?: number
  pageSizeOptions?: number[]
  onRowClick?: (record: T) => void
  error?: string
  // R68: Optional retry callback shown in the error state for network failures
  onRetry?: () => void
}

function buildAntColumns<T extends object>(
  columns: DataTableColumn<T>[],
  filters: Record<string, FilterValue | null>,
  setFilters: (f: Record<string, FilterValue | null>) => void,
  enableSorting: boolean,
  enableFiltering: boolean
): ColumnsType<T> {
  return columns.map((col) => {
    const colKey = col.key ?? String(col.dataIndex)
    const antCol: any = {
      key: colKey,
      title: col.title,
      dataIndex: col.dataIndex,
      width: col.width,
      align: col.align,
      fixed: col.fixed,
      render: col.render,
      ellipsis: col.ellipsis,
    }

    if (enableSorting && col.sorter) {
      // 调用方给的是**比较函数**时就用它本身。以前这里无条件覆盖成
      // "数字相减 / localeCompare('zh-CN')"，于是自定义排序被悄悄换掉 ——
      // 首页严重级排的是「重大>重要>一般」，实际出来是拼音序（一般→重大→重要）。
      antCol.sorter = typeof col.sorter === 'function'
        ? col.sorter
        : (a: any, b: any) => {
          const valA = a[col.dataIndex as keyof T]
          const valB = b[col.dataIndex as keyof T]
          if (typeof valA === 'number' && typeof valB === 'number') return valA - valB
          return String(valA ?? '').localeCompare(String(valB ?? ''), 'zh-CN')
        }
    }

    // 这三项以前**完全没往下传**：调用方写 `defaultSortOrder` / antd 原生 `filters` + `onFilter`
    // 都不生效（首页「分类」列就是 `filters` + `onFilter`，点了没反应）。
    // `filterType` 那一路（组件自己的搜索/日期下拉）保持不变，只在没有 `filterType` 时透传。
    if (col.defaultSortOrder) antCol.defaultSortOrder = col.defaultSortOrder
    if (enableFiltering && !col.filterType) {
      if (col.filters) antCol.filters = col.filters
      if (col.onFilter) antCol.onFilter = col.onFilter
    }

    if (enableFiltering && col.filterType) {
      switch (col.filterType) {
        case 'text':
          antCol.filterDropdown = ({ setSelectedKeys, selectedKeys, confirm }: any) => (
            <div style={{ padding: 8 }} onKeyDown={(e) => e.stopPropagation()}>
              <Input
                placeholder={`搜索 ${col.title}`}
                value={selectedKeys[0] as string}
                onChange={(e) => setSelectedKeys(e.target.value ? [e.target.value] : [])}
                onPressEnter={() => confirm()}
                style={{ width: 188, marginBottom: 8, display: 'block' }}
              />
              <Space>
                <Button
                  type="primary"
                  icon={<SearchOutlined />}
                  size="small"
                  onClick={() => confirm()}
                >
                  搜索
                </Button>
                <Button
                  size="small"
                  onClick={() => {
                    setSelectedKeys([])
                    confirm()
                    setFilters({ ...filters, [colKey]: null })
                  }}
                >
                  重置
                </Button>
              </Space>
            </div>
          )
          antCol.filterIcon = (filtered: boolean) => (
            <SearchOutlined style={{ color: filtered ? '#1677ff' : undefined }} />
          )
          antCol.onFilter = (value: unknown, record: T) => {
            const cell = record[col.dataIndex as keyof T]
            return String(cell ?? '').toLowerCase().includes(String(value).toLowerCase())
          }
          break

        case 'select':
          antCol.filters = col.filterOptions?.map((opt) => ({ text: opt.label, value: opt.value }))
          antCol.onFilter = (value: unknown, record: T) =>
            record[col.dataIndex as keyof T] === value
          break

        case 'dateRange':
          antCol.filterDropdown = ({ setSelectedKeys, selectedKeys, confirm }: any) => {
            return (
              <div style={{ padding: 8 }} onKeyDown={(e) => e.stopPropagation()}>
                <DatePicker.RangePicker
                  value={selectedKeys.length === 2 ? selectedKeys : undefined}
                  onChange={(dates) => {
                    if (dates && dates[0] && dates[1]) {
                      setSelectedKeys([dates[0], dates[1]])
                    } else {
                      setSelectedKeys([])
                    }
                  }}
                  style={{ width: 260, marginBottom: 8, display: 'block' }}
                />
                <Space>
                  <Button type="primary" size="small" onClick={() => confirm()}>
                    确定
                  </Button>
                  <Button
                    size="small"
                    onClick={() => {
                      setSelectedKeys([])
                      confirm()
                      setFilters({ ...filters, [colKey]: null })
                    }}
                  >
                    重置
                  </Button>
                </Space>
              </div>
            )
          }
          antCol.filterIcon = (filtered: boolean) => (
            <FilterOutlined style={{ color: filtered ? '#1677ff' : undefined }} />
          )
          break
      }
    }

    return antCol
  })
}

export default function DataTable<T extends object>({
  columns,
  data,
  dataSource,
  loading = false,
  rowKey = 'id',
  enableSorting = true,
  enableFiltering = true,
  enablePagination = true,
  pageSize = 10,
  pageSizeOptions = [10, 20, 50, 100],
  onRowClick,
  error,
  onRetry,
  // 这两个必须**从 restProps 里摘出来**：以前它们留在 restProps 里，而 `{...restProps}` 展开在
  // 组件自己那份 `pagination`/`onChange` 之后 ⇒ 调用方给一个半截对象（如 `{pageSize: 15}`）
  // 就把内部那份整块替换掉：`total`、`showTotal`、`pageSizeOptions`、受控的 `current` 全丢，
  // 而组件仍在按**内部状态**切片数据，于是 antd 显示的页码与实际数据开始各说各话。
  pagination: paginationProp,
  onChange: onChangeProp,
  ...restProps
}: DataTableProps<T>) {
  const [filters, setFilters] = useState<Record<string, FilterValue | null>>({})
  const [sorter, setSorter] = useState<SorterResult<T> | SorterResult<T>[]>({})
  const [pagination, setPagination] = useState({ current: 1, pageSize })

  const baseData = dataSource ?? data ?? []

  const antColumns = useMemo(
    () => buildAntColumns(columns, filters, setFilters, enableSorting, enableFiltering),
    [columns, filters, enableSorting, enableFiltering]
  )

  const filteredData = useMemo(() => {
    let result = [...baseData]

    Object.entries(filters).forEach(([key, value]) => {
      if (!value || value.length === 0) return
      const col = columns.find((c) => (c.key ?? String(c.dataIndex)) === key)
      if (!col) return

      if (col.filterType === 'text') {
        const searchVal = String(value[0]).toLowerCase()
        result = result.filter((row) =>
          String(row[col.dataIndex as keyof T] ?? '').toLowerCase().includes(searchVal)
        )
      } else if (col.filterType === 'select') {
        result = result.filter((row) => {
          const cellVal = row[col.dataIndex as keyof T]
          return (value as Array<unknown>).includes(cellVal)
        })
      } else if (col.filterType === 'dateRange' && value.length === 2) {
        const start = (value[0] as unknown as Dayjs).startOf('day')
        const end = (value[1] as unknown as Dayjs).endOf('day')
        result = result.filter((row) => {
          const date = row[col.dataIndex as keyof T]
          if (!date) return false
          const d = date instanceof Date ? dayjs(date) : typeof date === 'string' ? dayjs(date) : null
          return d != null && d.isAfter(start) && d.isBefore(end)
        })
      }
    })

    if (enableSorting && sorter && (sorter as SorterResult<T>).field) {
      const s = sorter as SorterResult<T>
      const field = s.field as keyof T
      const order = s.order
      if (order) {
        result.sort((a, b) => {
          const valA = a[field]
          const valB = b[field]
          let cmp = 0
          if (typeof valA === 'number' && typeof valB === 'number') {
            cmp = valA - valB
          } else {
            cmp = String(valA ?? '').localeCompare(String(valB ?? ''), 'zh-CN')
          }
          return order === 'ascend' ? cmp : -cmp
        })
      }
    }

    return result
  }, [baseData, filters, sorter, enableSorting, columns])

  const paginatedData = useMemo(() => {
    if (!enablePagination) return filteredData
    const start = (pagination.current - 1) * pagination.pageSize
    return filteredData.slice(start, start + pagination.pageSize)
  }, [filteredData, pagination, enablePagination])

  const handleTableChange = useCallback(
    (pag: any, fs: Record<string, FilterValue | null>, s: SorterResult<T> | SorterResult<T>[]) => {
      setPagination({ current: pag.current, pageSize: pag.pageSize })
      setFilters(fs)
      setSorter(s)
    },
    []
  )

  const handleResetFilters = useCallback(() => {
    setFilters({})
    setSorter({})
    setPagination({ current: 1, pageSize })
  }, [pageSize])

  if (error) {
    return (
      <div style={{ padding: 40, textAlign: 'center' }}>
        <Empty
          description={error}
          image={Empty.PRESENTED_IMAGE_SIMPLE}
        />
        {/* R68: Offer a retry action for network/transient errors */}
        {onRetry && (
          <Button
            type="primary"
            icon={<ReloadOutlined />}
            onClick={onRetry}
            style={{ marginTop: 16 }}
            aria-label="重试加载"
          >
            重试
          </Button>
        )}
      </div>
    )
  }

  return (
    <div>
      {enableFiltering && (
        <div style={{ marginBottom: 16 }}>
          <Button icon={<ReloadOutlined />} onClick={handleResetFilters}>
            重置筛选
          </Button>
        </div>
      )}
      <Table<T>
        columns={antColumns}
        dataSource={paginatedData}
        loading={loading}
        rowKey={rowKey as string}
        pagination={
          enablePagination
            ? {
                current: pagination.current,
                pageSize: pagination.pageSize,
                total: filteredData.length,
                pageSizeOptions,
                showSizeChanger: true,
                showQuickJumper: true,
                showTotal: (total) => `共 ${total} 条`,
                // 调用方的字段**叠加**在内部那份之上（不是替换）：想覆盖 `pageSize` 的页面
                // 照旧生效，而 `total`/`showTotal`/受控 `current` 不再凭空消失。
                ...(paginationProp && typeof paginationProp === 'object' ? paginationProp : {}),
              }
            : (paginationProp ?? false)
        }
        onChange={(pag, filt, sort, extra) => {
          // 内部切片状态要先更新，再让调用方接手（它若自己也记页码，两边看到的是同一次变化）
          handleTableChange(pag, filt, sort)
          onChangeProp?.(pag, filt, sort, extra)
        }}
        onRow={(record) => ({
          onClick: () => onRowClick?.(record),
          style: onRowClick ? { cursor: 'pointer' } : undefined,
        })}
        {...restProps}
      />
    </div>
  )
}
