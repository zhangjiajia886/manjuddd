import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Clapperboard, ShieldQuestion } from "lucide-react";
import type { Role } from "@/api/access";
import { Button, Card } from "@/components/ui";
import { FormField, TextInput } from "@/admin/components";
import { ErrorState } from "@/admin/components";
import { useCurrentUser, ROLE_LABELS, ROLE_PERMISSIONS } from "@/admin/auth";

const ALL_ROLES: Role[] = ["admin", "director", "reviewer", "operator", "creator"];

// 登录/用户切换页（过渡方案）：
// 后端暂无登录态与用户列表端点，此处通过 POST /users 创建操作者身份并持久化。
export function LoginPage() {
  const { createAndSetUser } = useCurrentUser();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [roles, setRoles] = useState<Role[]>(["admin"]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function toggleRole(r: Role) {
    setRoles((prev) =>
      prev.includes(r) ? prev.filter((x) => x !== r) : [...prev, r],
    );
  }

  async function submit() {
    if (!name.trim() || roles.length === 0) return;
    setSubmitting(true);
    setError(null);
    try {
      await createAndSetUser(name.trim(), roles);
      navigate("/admin/dashboard", { replace: true });
    } catch (e) {
      setError(e);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-base px-4 font-body text-text-hi">
      <Card className="w-full max-w-md">
        <div className="mb-5 flex items-center gap-2">
          <Clapperboard className="text-gold" size={22} />
          <div>
            <h1 className="font-display text-lg">漫剧后台 · 设置操作者</h1>
            <p className="text-xs text-text-low">
              后端暂无登录态，创建/指定当前操作者身份用于治理动作与权限
            </p>
          </div>
        </div>

        <div className="space-y-4">
          <FormField label="操作者名称" required>
            <TextInput
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="如：运营小明"
              onKeyDown={(e) => e.key === "Enter" && submit()}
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
            <p className="mt-2 flex items-start gap-1.5 text-[11px] text-text-low">
              <ShieldQuestion size={13} className="mt-0.5 shrink-0" />
              将授予权限：
              {roles.includes("admin")
                ? "全部权限"
                : [...new Set(roles.flatMap((r) => ROLE_PERMISSIONS[r]))].join(
                    "、",
                  ) || "无"}
            </p>
          </div>

          {Boolean(error) && <ErrorState error={error} />}

          <Button
            className="w-full"
            onClick={submit}
            disabled={submitting || !name.trim() || roles.length === 0}
          >
            {submitting ? "创建中…" : "进入后台"}
          </Button>
        </div>
      </Card>
    </div>
  );
}
