import { Table, type TableProps, type PaginationProps } from 'antd'
import { useMemo } from 'react'

export interface DataTableProps<T = unknown> extends TableProps<T> {
  data: T[]
  loading?: boolean
  pagination?: PaginationProps | false
  scrollY?: number
}

export default function DataTable<T extends object>({
  data,
  loading = false,
  pagination,
  scrollY,
  ...rest
}: DataTableProps<T>) {
  const defaultPagination = useMemo<PaginationProps | false>(
    () =>
      pagination === false
        ? false
        : {
            showSizeChanger: true,
            showQuickJumper: true,
            showTotal: (total: number) => `共 ${total} 条`,
            pageSizeOptions: ['10', '20', '50', '100'],
            ...pagination,
          },
    [pagination]
  )

  return (
    <Table<T>
      dataSource={data}
      loading={loading}
      pagination={defaultPagination}
      scroll={scrollY ? { y: scrollY } : undefined}
      rowKey="id"
      {...rest}
    />
  )
}
