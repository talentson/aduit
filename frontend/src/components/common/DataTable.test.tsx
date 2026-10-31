/**
 * DataTable 组件测试 - Round 105
 * 测试目标：表格渲染、排序、筛选、分页、行点击等核心功能
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import DataTable from './DataTable'
import type { DataTableColumn } from './DataTable'

// Mock antd 组件的样式相关属性，避免 CSS 模块问题
vi.mock('antd', async () => {
  const actual = await vi.importActual<typeof import('antd')>('antd')
  return {
    ...actual,
    Table: Object.assign(actual.Table, {
      displayName: 'Table',
    }) as typeof actual.Table,
  }
})

interface TestRecord {
  id: string
  name: string
  age: number
  status: string
  created_at: string
}

const mockData: TestRecord[] = [
  { id: '1', name: '张三', age: 25, status: 'active', created_at: '2024-01-01' },
  { id: '2', name: '李四', age: 30, status: 'inactive', created_at: '2024-01-02' },
  { id: '3', name: '王五', age: 28, status: 'active', created_at: '2024-01-03' },
  { id: '4', name: '赵六', age: 35, status: 'pending', created_at: '2024-01-04' },
  { id: '5', name: '钱七', age: 22, status: 'active', created_at: '2024-01-05' },
]

const baseColumns: DataTableColumn<TestRecord>[] = [
  {
    title: '姓名',
    dataIndex: 'name',
    key: 'name',
    sorter: true,
    filterType: 'text',
  },
  {
    title: '年龄',
    dataIndex: 'age',
    key: 'age',
    sorter: true,
    width: 100,
  },
  {
    title: '状态',
    dataIndex: 'status',
    key: 'status',
    filterType: 'select',
    filterOptions: [
      { label: '活跃', value: 'active' },
      { label: '非活跃', value: 'inactive' },
      { label: '待处理', value: 'pending' },
    ],
  },
]

describe('DataTable Component', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('基础渲染', () => {
    it('应该正确渲染表格数据', () => {
      render(<DataTable columns={baseColumns} data={mockData} />)

      // 验证表头
      expect(screen.getByText('姓名')).toBeInTheDocument()
      expect(screen.getByText('年龄')).toBeInTheDocument()
      expect(screen.getByText('状态')).toBeInTheDocument()

      // 验证数据行
      expect(screen.getByText('张三')).toBeInTheDocument()
      expect(screen.getByText('李四')).toBeInTheDocument()
      expect(screen.getByText('王五')).toBeInTheDocument()
    })

    it('应该显示正确的列数', () => {
      render(<DataTable columns={baseColumns} data={mockData} />)

      const headers = screen.getAllByRole('columnheader')
      expect(headers.length).toBe(baseColumns.length)
    })

    it('空数据时应该显示空状态', () => {
      render(<DataTable columns={baseColumns} data={[]} />)

      // antd Table 在空数据时会显示空状态
      expect(screen.queryByText('张三')).not.toBeInTheDocument()
    })

    it('loading 状态应该正确显示', () => {
      render(<DataTable columns={baseColumns} data={mockData} loading={true} />)

      // antd Table 在 loading 时会显示加载指示器
      const table = screen.getByRole('table')
      expect(table).toBeInTheDocument()
    })
  })

  describe('分页功能', () => {
    it('应该启用分页并显示分页信息', () => {
      render(<DataTable columns={baseColumns} data={mockData} enablePagination={true} pageSize={2} />)

      // 验证分页组件存在
      expect(screen.getByText(/共/)).toBeInTheDocument()
    })

    it('应该根据 pageSize 限制显示的数据量', () => {
      render(<DataTable columns={baseColumns} data={mockData} enablePagination={true} pageSize={2} />)

      // 第一页应该只显示 2 条数据
      expect(screen.getByText('张三')).toBeInTheDocument()
      expect(screen.getByText('李四')).toBeInTheDocument()
      // 第三页的数据不应该在第一页显示
      expect(screen.queryByText('王五')).not.toBeInTheDocument()
    })

    it('调用方传半截 pagination 时，内部那份 total / showTotal 不再被整块替换（缺陷 S9 另一半）', () => {
      // 旧写法：`{...restProps}` 展开在内部 pagination 之后 ⇒ 这里传进去的 `{pageSize: 2}`
      // 把整份替换掉，`total`/`showTotal`/受控 `current` 全丢，pager 上再也读不出"共 5 条"。
      render(
        <DataTable columns={baseColumns} data={mockData} enablePagination pageSize={2}
          pagination={{ pageSize: 2 }} />,
      )
      expect(screen.getByText('共 5 条')).toBeTruthy()
    })

    it('禁用分页时应该显示所有数据', () => {
      render(<DataTable columns={baseColumns} data={mockData} enablePagination={false} />)

      // 所有数据都应该显示
      expect(screen.getByText('张三')).toBeInTheDocument()
      expect(screen.getByText('李四')).toBeInTheDocument()
      expect(screen.getByText('王五')).toBeInTheDocument()
      expect(screen.getByText('赵六')).toBeInTheDocument()
      expect(screen.getByText('钱七')).toBeInTheDocument()
    })
  })

  describe('排序功能', () => {
    it('应该支持点击列头进行排序', async () => {
      render(<DataTable columns={baseColumns} data={mockData} enableSorting={true} />)

      const nameHeader = screen.getByText('姓名')

      // 点击排序
      fireEvent.click(nameHeader)

      // 验证排序后数据顺序改变
      await waitFor(() => {
        const rows = screen.getAllByRole('row')
        expect(rows.length).toBeGreaterThan(0)
      })
    })

    it('禁用排序时不应该响应点击', () => {
      render(<DataTable columns={baseColumns} data={mockData} enableSorting={false} />)

      const nameHeader = screen.getByText('姓名')
      fireEvent.click(nameHeader)

      // 数据顺序应该保持不变
      const rows = screen.getAllByRole('row')
      expect(rows.length).toBeGreaterThan(0)
    })

    // ⚠️ 上面两条只断言了"有行"，对**顺序**什么都没判 —— 所以它们在这个组件把调用方的
    // 比较函数悄悄换成自带 `localeCompare('zh-CN')` 的缺陷（S9）下照样绿。下面两条才钉顺序。
    describe('调用方的比较函数与透传（缺陷 S9）', () => {
      const RANK = ['一般', '重要', '重大']
      const rankData: TestRecord[] = [
        { id: '1', name: '甲', age: 1, status: '一般', created_at: '2024-01-01' },
        { id: '2', name: '乙', age: 2, status: '重大', created_at: '2024-01-02' },
        { id: '3', name: '丙', age: 3, status: '重要', created_at: '2024-01-03' },
      ]
      const sevColumns: DataTableColumn<TestRecord>[] = [
        {
          title: '级别',
          dataIndex: 'status',
          key: 'status',
          sorter: (a, b) => RANK.indexOf(b.status) - RANK.indexOf(a.status),
          defaultSortOrder: 'ascend',
        },
      ]
      const firstColumnTexts = () =>
        screen.getAllByRole('row')
          .map((row) => row.querySelector('td')?.textContent ?? '')
          .filter((t) => RANK.includes(t as (typeof RANK)[number]))

      it('默认序就用调用方给的比较函数，而不是组件自带的拼音序', () => {
        render(<DataTable columns={sevColumns} data={rankData} enableSorting={true} />)
        // 这个比较函数是"降秩"写的（重大在前），配合 defaultSortOrder:'ascend' 直接生效。
        // 旧实现两件事都不成立：比较函数被换成 localeCompare('zh-CN')（一般→重大→重要），
        // 且 `defaultSortOrder` 根本没往下传 ⇒ 初始就是数据原序（一般、重大、重要）。
        expect(firstColumnTexts()).toEqual(['重大', '重要', '一般'])
      })

      it('antd 原生的 filters + onFilter 在没有 filterType 时透传，列头才会长出筛选入口', () => {
        const filteredCols: DataTableColumn<TestRecord>[] = [
          {
            title: '级别',
            dataIndex: 'status',
            key: 'status',
            filters: RANK.map((r) => ({ text: r, value: r })),
            onFilter: (value, record) => record.status === value,
          },
        ]
        const { container } = render(<DataTable columns={filteredCols} data={rankData} enableFiltering={true} />)
        expect(container.querySelector('.ant-table-filter-column')).toBeTruthy()
      })
    })
  })

  describe('行点击事件', () => {
    it('应该触发行点击回调', async () => {
      const onRowClick = vi.fn()
      render(
        <DataTable
          columns={baseColumns}
          data={mockData}
          onRowClick={onRowClick}
        />
      )

      const firstRow = screen.getByText('张三')
      fireEvent.click(firstRow)

      expect(onRowClick).toHaveBeenCalledWith(mockData[0])
    })

    it('未提供回调时不应该报错', () => {
      render(<DataTable columns={baseColumns} data={mockData} />)

      const firstRow = screen.getByText('张三')
      expect(() => fireEvent.click(firstRow)).not.toThrow()
    })
  })

  describe('自定义渲染', () => {
    it('应该支持自定义列渲染', () => {
      const columnsWithRender: DataTableColumn<TestRecord>[] = [
        {
          title: '姓名',
          dataIndex: 'name',
          key: 'name',
          render: (value: string) => <strong data-testid="custom-name">{value}</strong>,
        },
      ]

      render(<DataTable columns={columnsWithRender} data={mockData} />)

      const customNames = screen.getAllByTestId('custom-name')
      expect(customNames.length).toBeGreaterThan(0)
      expect(customNames[0]).toHaveTextContent('张三')
    })
  })

  describe('错误处理', () => {
    it('应该显示错误信息', () => {
      const errorMessage = '加载数据失败'
      render(<DataTable columns={baseColumns} data={mockData} error={errorMessage} />)

      expect(screen.getByText(errorMessage)).toBeInTheDocument()
    })
  })

  describe('数据源兼容性', () => {
    it('应该支持 data 属性', () => {
      render(<DataTable columns={baseColumns} data={mockData} />)
      expect(screen.getByText('张三')).toBeInTheDocument()
    })

    it('应该支持 dataSource 属性', () => {
      render(<DataTable columns={baseColumns} dataSource={mockData} />)
      expect(screen.getByText('张三')).toBeInTheDocument()
    })

    it('dataSource 应该优先于 data', () => {
      const alternativeData = [
        { id: '10', name: '测试用户', age: 40, status: 'active', created_at: '2024-01-10' },
      ]

      render(
        <DataTable
          columns={baseColumns}
          data={mockData}
          dataSource={alternativeData}
        />
      )

      expect(screen.getByText('测试用户')).toBeInTheDocument()
      expect(screen.queryByText('张三')).not.toBeInTheDocument()
    })
  })

  describe('自定义 rowKey', () => {
    it('应该支持自定义 rowKey', () => {
      render(
        <DataTable
          columns={baseColumns}
          data={mockData}
          rowKey="name"
        />
      )

      const rows = screen.getAllByRole('row')
      expect(rows.length).toBeGreaterThan(0)
    })
  })
})
