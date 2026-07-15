import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { GitPullRequestArrow, Search, Check, X, Play } from "lucide-react";
import type { ChangeSetResponse } from "@/api/changeSets";
import { changeSetsApi } from "@/api/changeSets";
import { Button, Card, StatusPill } from "@/components/ui";
import {
  PageHeader,
  FormField,
  TextInput,
  ErrorState,
  EmptyState,
  ConfirmDialog,
} from "@/admin/components";
import { useCurrentUser } from "@/admin/auth";

type Action = "approve" | "reject" | "apply";

// 变更审批：按 ID 查询变更集 → 审批/驳回/应用（后端无列表端点）。
export function ChangeSetsPage() {
  const { currentUser } = useCurrentUser();
  const [idInput, setIdInput] = useState("");
  const [cs, setCs] = useState<ChangeSetResponse | null>(null);
  const [action, setAction] = useState<Action | null>(null);
  const [comment, setComment] = useState("");

  const lookupMut = useMutation({
    mutationFn: (id: string) => changeSetsApi.get(id),
    onSuccess: (data) => setCs(data),
  });

  const actionMut = useMutation({
    mutationFn: () => {
      const id = cs!.id;
      if (action === "approve")
        return changeSetsApi.approve(id, {
          reviewer_id: currentUser?.id ?? "",
          comment,
        });
      if (action === "reject")
        return changeSetsApi.reject(id, {
          reviewer_id: currentUser?.id ?? "",
          comment,
        });
      return changeSetsApi.apply(id);
    },
    onSuccess: (data) => {
      setCs(data);
      setAction(null);
      setComment("");
    },
  });

  return (
    <div>
      <PageHeader
        title="变更审批"
        description="Agent 提交的变更集 · 审批 / 驳回 / 应用（按 ID 查询）"
      />

      <Card className="mb-4">
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <FormField label="变更集 ID" required>
              <TextInput
                value={idInput}
                onChange={(e) => setIdInput(e.target.value)}
                placeholder="change_set_id"
                onKeyDown={(e) =>
                  e.key === "Enter" &&
                  idInput.trim() &&
                  lookupMut.mutate(idInput.trim())
                }
              />
            </FormField>
          </div>
          <Button
            onClick={() => idInput.trim() && lookupMut.mutate(idInput.trim())}
            disabled={lookupMut.isPending}
          >
            <Search size={14} /> 查询
          </Button>
        </div>
        {Boolean(lookupMut.error) && (
          <div className="mt-3">
            <ErrorState error={lookupMut.error} />
          </div>
        )}
      </Card>

      {!cs ? (
        <EmptyState title="输入变更集 ID 查询" />
      ) : (
        <Card>
          <div className="mb-4 flex items-start justify-between">
            <div className="flex items-center gap-3">
              <GitPullRequestArrow className="text-gold" size={20} />
              <div>
                <div className="flex items-center gap-2">
                  <code className="text-sm text-text-hi">{cs.id.slice(0, 12)}</code>
                  <StatusPill status={cs.status} />
                  {cs.requires_approval && (
                    <span className="rounded-full border border-amber/40 bg-amber/10 px-2 py-0.5 text-[11px] text-amber">
                      需审批
                    </span>
                  )}
                </div>
                <div className="mt-1 text-xs text-text-mid">
                  目标：{cs.target_aggregate_type} ·{" "}
                  <code>{cs.target_aggregate_id.slice(0, 8)}</code>
                </div>
              </div>
            </div>
            <div className="flex gap-2">
              <Button
                variant="ghost"
                onClick={() => setAction("approve")}
                disabled={!cs.requires_approval}
              >
                <Check size={14} /> 通过
              </Button>
              <Button
                variant="danger"
                onClick={() => setAction("reject")}
                disabled={!cs.requires_approval}
              >
                <X size={14} /> 驳回
              </Button>
              <Button onClick={() => setAction("apply")}>
                <Play size={14} /> 应用
              </Button>
            </div>
          </div>

          {cs.reason && (
            <p className="mb-3 text-sm text-text-mid">理由：{cs.reason}</p>
          )}

          <div className="mb-2 text-xs text-text-mid">
            变更操作（{cs.operations.length}）
          </div>
          <div className="space-y-2">
            {cs.operations.map((op, i) => (
              <div key={i} className="rounded-lg border border-border p-2.5">
                <span className="rounded border border-cyan/40 px-1.5 py-0.5 text-[11px] text-cyan">
                  {op.op_type}
                </span>
                <pre className="mt-1.5 overflow-x-auto text-[11px] text-text-mid">
                  {JSON.stringify(op.payload, null, 2)}
                </pre>
              </div>
            ))}
          </div>

          {cs.reviewer_id && (
            <p className="mt-3 text-[11px] text-text-low">
              审批人 {cs.reviewer_id.slice(0, 8)}
              {cs.review_comment && ` · ${cs.review_comment}`}
            </p>
          )}
        </Card>
      )}

      <ConfirmDialog
        open={action != null}
        title={
          action === "approve"
            ? "通过变更集"
            : action === "reject"
              ? "驳回变更集"
              : "应用变更集"
        }
        danger={action === "reject"}
        confirmLabel={
          action === "approve" ? "通过" : action === "reject" ? "驳回" : "应用"
        }
        loading={actionMut.isPending}
        onCancel={() => {
          setAction(null);
          setComment("");
        }}
        onConfirm={() => actionMut.mutate()}
        description={
          <div className="space-y-3">
            {action === "apply" ? (
              <p className="text-text-mid">
                将应用该变更集到目标聚合。高风险变更须先审批通过。
              </p>
            ) : (
              <>
                <p className="text-text-mid">
                  审批人：{currentUser?.name ?? "（未设置）"}
                </p>
                <FormField label="意见">
                  <TextInput
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    placeholder="审批意见"
                  />
                </FormField>
              </>
            )}
            {Boolean(actionMut.error) && <ErrorState error={actionMut.error} />}
          </div>
        }
      />
    </div>
  );
}
