import { useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { UserPlus } from "lucide-react";
import type { Role, UserResponse } from "@/api/access";
import { accessApi } from "@/api/access";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  FormField,
  TextInput,
  ErrorState,
} from "@/admin/components";
import {
  ROLE_LABELS,
  PERMISSION_LABELS,
  ROLE_PERMISSIONS,
  useCurrentUser,
} from "@/admin/auth";

const ALL_ROLES: Role[] = ["admin", "director", "reviewer", "operator", "creator"];
const CREATED_KEY = "manju.admin.createdUsers";

// 后端仅有 POST /users（无用户列表端点）：
// 本页可创建用户并授予角色；已创建用户在本地会话缓存展示，并如实标注限制。
function loadCreated(): UserResponse[] {
  try {
    const raw = localStorage.getItem(CREATED_KEY);
    return raw ? (JSON.parse(raw) as UserResponse[]) : [];
  } catch {
    return [];
  }
}

export function UsersPage() {
  const { currentUser, setCurrentUser } = useCurrentUser();
  const [users, setUsers] = useState<UserResponse[]>(() => {
    const created = loadCreated();
    // 确保当前用户在列表中
    if (currentUser && !created.some((u) => u.id === currentUser.id)) {
      return [currentUser, ...created];
    }
    return created;
  });
  const [name, setName] = useState("");
  const [roles, setRoles] = useState<Role[]>(["creator"]);

  const createMut = useMutation({
    mutationFn: () => accessApi.createUser({ name: name.trim(), roles }),
    onSuccess: (user) => {
      const next = [user, ...users.filter((u) => u.id !== user.id)];
      setUsers(next);
      localStorage.setItem(CREATED_KEY, JSON.stringify(next));
      setName("");
      setRoles(["creator"]);
    },
  });

  function toggleRole(r: Role) {
    setRoles((prev) =>
      prev.includes(r) ? prev.filter((x) => x !== r) : [...prev, r],
    );
  }

  const columns = useMemo<ColumnDef<UserResponse, unknown>[]>(
    () => [
      {
        header: "名称",
        accessorKey: "name",
        cell: ({ row }) => (
          <div className="flex items-center gap-2">
            <span className="text-text-hi">{row.original.name}</span>
            {row.original.id === currentUser?.id && (
              <span className="rounded-full border border-cyan/40 bg-cyan/10 px-1.5 py-0.5 text-[10px] text-cyan">
                当前
              </span>
            )}
          </div>
        ),
      },
      {
        header: "角色",
        accessorFn: (u) => u.roles.join(","),
        cell: ({ row }) => (
          <div className="flex flex-wrap gap-1">
            {row.original.roles.map((r) => (
              <span
                key={r}
                className="rounded border border-border px-1.5 py-0.5 text-xs text-text-mid"
              >
                {ROLE_LABELS[r as Role] ?? r}
              </span>
            ))}
          </div>
        ),
      },
      {
        header: "权限",
        accessorFn: (u) => u.permissions.length,
        cell: ({ row }) => (
          <span className="text-xs text-text-low">
            {row.original.permissions.length} 项
          </span>
        ),
      },
      {
        header: "ID",
        accessorKey: "id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.id.slice(0, 8)}
          </code>
        ),
      },
      {
        header: "操作",
        id: "actions",
        cell: ({ row }) =>
          row.original.id === currentUser?.id ? (
            <span className="text-xs text-text-low">—</span>
          ) : (
            <button
              onClick={() => setCurrentUser(row.original)}
              className="text-xs text-cyan hover:underline"
            >
              切换为该用户
            </button>
          ),
      },
    ],
    [currentUser, setCurrentUser],
  );

  const grantedPerms = roles.includes("admin")
    ? "全部权限"
    : [...new Set(roles.flatMap((r) => ROLE_PERMISSIONS[r]))]
        .map((p) => PERMISSION_LABELS[p])
        .join("、") || "无";

  return (
    <div>
      <PageHeader
        title="用户与权限"
        description="创建操作者并授予角色 · 后端仅支持建用户，列表为本地会话缓存"
        badge={
          <span className="rounded-full border border-amber/40 bg-amber/10 px-2 py-0.5 text-[11px] text-amber">
            只读/部分
          </span>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
        <Card>
          <div className="mb-3 text-sm text-text-hi">用户列表</div>
          <DataTable
            columns={columns}
            data={users}
            searchPlaceholder="搜索用户…"
            emptyLabel="暂无用户，右侧创建"
          />
        </Card>

        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <UserPlus size={16} className="text-gold" />
            新建用户
          </div>
          <div className="space-y-4">
            <FormField label="名称" required>
              <TextInput
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="如：审核小红"
              />
            </FormField>

            <div>
              <div className="mb-1.5 text-xs text-text-mid">角色（可多选）</div>
              <div className="flex flex-wrap gap-2">
                {ALL_ROLES.map((r) => {
                  const active = roles.includes(r);
                  return (
                    <button
                      key={r}
                      onClick={() => toggleRole(r)}
                      className={
                        active
                          ? "rounded-lg border border-cyan/60 bg-cyan/10 px-3 py-1.5 text-sm text-cyan"
                          : "rounded-lg border border-border px-3 py-1.5 text-sm text-text-mid hover:text-text-hi"
                      }
                    >
                      {ROLE_LABELS[r]}
                    </button>
                  );
                })}
              </div>
              <p className="mt-2 text-[11px] text-text-low">
                将授予：{grantedPerms}
              </p>
            </div>

            {Boolean(createMut.error) && (
              <ErrorState error={createMut.error} />
            )}

            <Button
              className="w-full"
              onClick={() => createMut.mutate()}
              disabled={createMut.isPending || !name.trim() || roles.length === 0}
            >
              {createMut.isPending ? "创建中…" : "创建用户"}
            </Button>

            <p className="text-[11px] text-text-low">
              受限：后端暂无用户列表/改角色/停用端点，改角色需重建用户。
            </p>
          </div>
        </Card>
      </div>
    </div>
  );
}
