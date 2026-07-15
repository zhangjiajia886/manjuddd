import { useEffect, useMemo, useState } from "react";
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
  type RowSelectionState,
  type VisibilityState,
} from "@tanstack/react-table";
import {
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Download,
  Search,
  Columns3,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { EmptyState, LoadingState } from "./States";

interface DataTableProps<T> {
  columns: ColumnDef<T, unknown>[];
  data: T[];
  loading?: boolean;
  // 全局关键字搜索
  searchable?: boolean;
  searchPlaceholder?: string;
  // 行选择（批量操作）
  enableSelection?: boolean;
  onSelectionChange?: (rows: T[]) => void;
  // 批量操作区（选中行 > 0 时展示）
  batchActions?: (rows: T[]) => React.ReactNode;
  // CSV 导出
  exportable?: boolean;
  exportFileName?: string;
  pageSize?: number;
  emptyLabel?: string;
}

// 企业级数据表：客户端分页/排序/过滤/列显隐/批量选择/CSV 导出。
// 后端多数 list 端点暂无服务端分页，先做客户端分页；后端补 page/size 后可平滑切换。
export function DataTable<T>({
  columns,
  data,
  loading,
  searchable = true,
  searchPlaceholder = "搜索…",
  enableSelection = false,
  onSelectionChange,
  batchActions,
  exportable = false,
  exportFileName = "export.csv",
  pageSize = 20,
  emptyLabel,
}: DataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [globalFilter, setGlobalFilter] = useState("");
  const [rowSelection, setRowSelection] = useState<RowSelectionState>({});
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>({});
  const [showColMenu, setShowColMenu] = useState(false);

  const selectionColumn = useMemo<ColumnDef<T, unknown>>(
    () => ({
      id: "__select",
      header: ({ table }) => (
        <input
          type="checkbox"
          checked={table.getIsAllRowsSelected()}
          onChange={table.getToggleAllRowsSelectedHandler()}
          className="cursor-pointer accent-cyan"
        />
      ),
      cell: ({ row }) => (
        <input
          type="checkbox"
          checked={row.getIsSelected()}
          onChange={row.getToggleSelectedHandler()}
          className="cursor-pointer accent-cyan"
        />
      ),
      enableSorting: false,
      size: 36,
    }),
    [],
  );

  const finalColumns = useMemo(
    () => (enableSelection ? [selectionColumn, ...columns] : columns),
    [enableSelection, selectionColumn, columns],
  );

  const table = useReactTable({
    data,
    columns: finalColumns,
    state: { sorting, globalFilter, rowSelection, columnVisibility },
    enableRowSelection: enableSelection,
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    onRowSelectionChange: (updater) => {
      setRowSelection((prev) => {
        const next = typeof updater === "function" ? updater(prev) : updater;
        return next;
      });
    },
    onColumnVisibilityChange: setColumnVisibility,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize } },
  });

  const selectedRows = table
    .getSelectedRowModel()
    .rows.map((r) => r.original);

  // 选中变化时通知父组件消费（依赖 rowSelection，避免每次渲染触发）。
  useEffect(() => {
    onSelectionChange?.(selectedRows);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rowSelection]);

  function exportCsv() {
    const visibleCols = table
      .getVisibleLeafColumns()
      .filter((c) => c.id !== "__select");
    const headers = visibleCols.map((c) => {
      const h = c.columnDef.header;
      return typeof h === "string" ? h : c.id;
    });
    const rows = table.getFilteredRowModel().rows.map((row) =>
      visibleCols.map((c) => {
        const val = row.getValue(c.id);
        const s = val == null ? "" : String(val);
        return `"${s.replace(/"/g, '""')}"`;
      }),
    );
    const csv = [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = exportFileName;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-3">
      {/* 工具栏 */}
      <div className="flex items-center gap-2">
        {searchable && (
          <div className="relative">
            <Search
              size={14}
              className="absolute left-2.5 top-1/2 -translate-y-1/2 text-text-low"
            />
            <input
              value={globalFilter}
              onChange={(e) => setGlobalFilter(e.target.value)}
              placeholder={searchPlaceholder}
              className="w-64 rounded-lg border border-border bg-base px-3 py-1.5 pl-8 text-sm text-text-hi outline-none focus:border-cyan/60"
            />
          </div>
        )}

        <div className="ml-auto flex items-center gap-2">
          {enableSelection && selectedRows.length > 0 && batchActions && (
            <div className="flex items-center gap-2 rounded-lg border border-cyan/40 bg-cyan/5 px-3 py-1 text-xs text-cyan">
              已选 {selectedRows.length} 项
              {batchActions(selectedRows)}
            </div>
          )}
          {exportable && (
            <button
              onClick={exportCsv}
              className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs text-text-mid hover:text-text-hi"
            >
              <Download size={14} /> 导出 CSV
            </button>
          )}
          <div className="relative">
            <button
              onClick={() => setShowColMenu((v) => !v)}
              className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs text-text-mid hover:text-text-hi"
            >
              <Columns3 size={14} /> 列
            </button>
            {showColMenu && (
              <div className="absolute right-0 top-9 z-50 w-44 rounded-lg border border-border bg-surface p-2 shadow-glow">
                {table
                  .getAllLeafColumns()
                  .filter((c) => c.id !== "__select")
                  .map((col) => (
                    <label
                      key={col.id}
                      className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-xs text-text-mid hover:bg-base/60"
                    >
                      <input
                        type="checkbox"
                        checked={col.getIsVisible()}
                        onChange={col.getToggleVisibilityHandler()}
                        className="accent-cyan"
                      />
                      {typeof col.columnDef.header === "string"
                        ? col.columnDef.header
                        : col.id}
                    </label>
                  ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 表格 */}
      <div className="overflow-x-auto rounded-xl border border-border">
        <table className="w-full text-sm">
          <thead className="border-b border-border bg-surface/40">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((header) => (
                  <th
                    key={header.id}
                    className="px-3 py-2.5 text-left font-medium text-text-mid"
                  >
                    {header.isPlaceholder ? null : (
                      <button
                        className={cn(
                          "flex items-center gap-1",
                          header.column.getCanSort() && "cursor-pointer select-none",
                        )}
                        onClick={header.column.getToggleSortingHandler()}
                      >
                        {flexRender(
                          header.column.columnDef.header,
                          header.getContext(),
                        )}
                        {header.column.getCanSort() && (
                          <ArrowUpDown size={12} className="text-text-low" />
                        )}
                      </button>
                    )}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={finalColumns.length}>
                  <LoadingState />
                </td>
              </tr>
            ) : table.getRowModel().rows.length === 0 ? (
              <tr>
                <td colSpan={finalColumns.length}>
                  <EmptyState title={emptyLabel ?? "暂无数据"} />
                </td>
              </tr>
            ) : (
              table.getRowModel().rows.map((row) => (
                <tr
                  key={row.id}
                  className="border-b border-border/50 last:border-0 hover:bg-base/40"
                >
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className="px-3 py-2.5 text-text-hi">
                      {flexRender(
                        cell.column.columnDef.cell,
                        cell.getContext(),
                      )}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* 分页 */}
      {!loading && data.length > 0 && (
        <div className="flex items-center justify-between text-xs text-text-mid">
          <span>
            共 {table.getFilteredRowModel().rows.length} 条 · 第{" "}
            {table.getState().pagination.pageIndex + 1} /{" "}
            {table.getPageCount() || 1} 页
          </span>
          <div className="flex items-center gap-1">
            <button
              onClick={() => table.previousPage()}
              disabled={!table.getCanPreviousPage()}
              className="rounded-md border border-border p-1 disabled:opacity-40"
            >
              <ChevronLeft size={14} />
            </button>
            <button
              onClick={() => table.nextPage()}
              disabled={!table.getCanNextPage()}
              className="rounded-md border border-border p-1 disabled:opacity-40"
            >
              <ChevronRight size={14} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
