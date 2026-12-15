import { useTable, type ColumnDef } from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { cn } from "@/utils/cn";
import { tableFeatureSet, type Features } from "./tableFeatures";

interface DataTableProps<T extends object> {
  data: T[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  columns: ColumnDef<Features, T, any>[];
  caption: string;
  getRowId?: (row: T) => string;
  initialSort?: { id: string; desc: boolean }[];
  dense?: boolean;
  rowClassName?: (row: T) => string | undefined;
}

/** Accessible, sortable table. Sorting is client-side over the rows already loaded. */
export function DataTable<T extends object>({ data, columns, caption, getRowId, initialSort, dense, rowClassName }: DataTableProps<T>) {
  const table = useTable({
    features: tableFeatureSet,
    columns,
    data,
    getRowId: getRowId ? (row: T) => getRowId(row) : undefined,
    initialState: { sorting: initialSort ?? [] },
  });

  return (
    <div role="region" aria-label={caption} tabIndex={0} className="relative overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-elevated text-left text-xs text-fg-2">
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id}>
              {group.headers.map((header) => {
                const sorted = header.column.getIsSorted();
                const canSort = header.column.getCanSort();
                return (
                  <th
                    key={header.id}
                    scope="col"
                    aria-sort={sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : canSort ? "none" : undefined}
                    className="border-b border-line px-3 py-2 font-medium whitespace-nowrap"
                  >
                    {canSort ? (
                      <button
                        type="button"
                        onClick={header.column.getToggleSortingHandler()}
                        className="inline-flex items-center gap-1 rounded hover:text-fg"
                      >
                        <table.FlexRender header={header} />
                        {sorted === "asc" ? <ArrowUp aria-hidden className="size-3" /> : sorted === "desc" ? <ArrowDown aria-hidden className="size-3" /> : <ArrowUpDown aria-hidden className="size-3 opacity-50" />}
                      </button>
                    ) : (
                      <table.FlexRender header={header} />
                    )}
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr key={row.id} className={cn("border-b border-line last:border-b-0 hover:bg-elevated/60", rowClassName?.(row.original))}>
              {row.getAllCells().map((cell) => (
                <td key={cell.id} className={cn("px-3 align-top", dense ? "py-1.5" : "py-2")}>
                  <table.FlexRender cell={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
