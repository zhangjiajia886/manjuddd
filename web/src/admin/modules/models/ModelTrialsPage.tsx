import { useMemo, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { FlaskConical, Play, Trophy, Star } from "lucide-react";
import type {
  ModelTrialResultResponse,
  ModelTrialSessionResponse,
} from "@/api/modelGovernance";
import { modelGovernanceApi } from "@/api/modelGovernance";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  FormField,
  TextInput,
  TextArea,
  ConfirmDialog,
} from "@/admin/components";
import { useCurrentUser } from "@/admin/auth";

// 批量评测与选优：对调用点并行试用多个候选模型 → 自动评分 → 人工评分 → 选最佳。
export function ModelTrialsPage() {
  const { currentUser } = useCurrentUser();
  const [callPointId, setCallPointId] = useState("");
  const [inputText, setInputText] = useState("");
  const [modelIdsText, setModelIdsText] = useState("");
  const [session, setSession] = useState<ModelTrialSessionResponse | null>(null);
  const [scoring, setScoring] = useState<{ modelId: string } | null>(null);
  const [scoreValue, setScoreValue] = useState("");
  const [selecting, setSelecting] = useState(false);
  const [writeBinding, setWriteBinding] = useState(false);

  const callPointsQ = useQuery({
    queryKey: ["admin", "model-call-points"],
    queryFn: () => modelGovernanceApi.listCallPoints(),
  });

  const runMut = useMutation({
    mutationFn: () =>
      modelGovernanceApi.runTrial({
        call_point_id: callPointId,
        input_text: inputText.trim(),
        model_ids: modelIdsText
          .split(/[,\n]/)
          .map((s) => s.trim())
          .filter(Boolean),
      }),
    onSuccess: (s) => setSession(s),
  });

  const scoreMut = useMutation({
    mutationFn: () =>
      modelGovernanceApi.scoreTrial(session!.session_id, {
        model_id: scoring!.modelId,
        score: Number(scoreValue),
      }),
    onSuccess: (s) => {
      setSession(s);
      setScoring(null);
      setScoreValue("");
    },
  });

  const selectMut = useMutation({
    mutationFn: () =>
      modelGovernanceApi.selectBest(session!.session_id, {
        decided_by: currentUser?.id,
        write_binding: writeBinding,
      }),
    onSuccess: () => setSelecting(false),
  });

  const rankOf = (modelId: string) =>
    session ? session.ranked_model_ids.indexOf(modelId) : -1;

  const columns = useMemo<ColumnDef<ModelTrialResultResponse, unknown>[]>(
    () => [
      {
        header: "排名",
        id: "rank",
        cell: ({ row }) => {
          const rank = rankOf(row.original.model_id);
          return rank === 0 ? (
            <Trophy size={15} className="text-gold" />
          ) : (
            <span className="text-text-low">{rank >= 0 ? rank + 1 : "—"}</span>
          );
        },
      },
      {
        header: "模型",
        accessorKey: "model_id",
        cell: ({ row }) => (
          <div>
            <div className="text-text-hi">{row.original.model_id}</div>
            <code className="text-[10px] text-text-low">
              {row.original.platform}
            </code>
          </div>
        ),
      },
      {
        header: "状态",
        accessorFn: (r) => (r.succeeded ? "成功" : "失败"),
        cell: ({ row }) =>
          row.original.succeeded ? (
            <span className="text-jade">成功</span>
          ) : (
            <span className="text-rose" title={row.original.error ?? ""}>
              失败
            </span>
          ),
      },
      { header: "耗时", accessorFn: (r) => `${Math.round(r.latency_ms)}ms` },
      { header: "成本", accessorFn: (r) => `¥${r.cost_cny.toFixed(4)}` },
      {
        header: "质量分",
        accessorFn: (r) => r.quality_score ?? "—",
        cell: ({ row }) => (
          <span className="text-text-mid">
            {row.original.quality_score?.toFixed(2) ?? "—"}
          </span>
        ),
      },
      {
        header: "综合分",
        accessorFn: (r) => r.comprehensive_score ?? 0,
        cell: ({ row }) => (
          <span className="font-medium text-cyan">
            {row.original.comprehensive_score?.toFixed(2) ?? "—"}
          </span>
        ),
      },
      {
        header: "操作",
        id: "actions",
        cell: ({ row }) => (
          <button
            onClick={() => {
              setScoring({ modelId: row.original.model_id });
              setScoreValue(String(row.original.quality_score ?? ""));
            }}
            className="flex items-center gap-1 text-xs text-cyan hover:underline"
          >
            <Star size={13} /> 评分
          </button>
        ),
      },
    ],
    [session],
  );

  const canRun =
    !!callPointId && !!inputText.trim() && !!modelIdsText.trim();

  return (
    <div>
      <PageHeader
        title="批量评测与选优"
        description="并行试用候选模型 · 自动+人工评分 · 选最佳并可写入默认绑定"
      />

      <Card className="mb-4">
        <div className="grid gap-3 md:grid-cols-2">
          <FormField label="调用点" required>
            <select
              value={callPointId}
              onChange={(e) => setCallPointId(e.target.value)}
              className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            >
              <option value="">选择调用点…</option>
              {(callPointsQ.data ?? []).map((cp) => (
                <option key={cp.call_point_id} value={cp.call_point_id}>
                  {cp.name}（{cp.modality}）
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="候选模型 ID" required hint="逗号或换行分隔">
            <TextInput
              value={modelIdsText}
              onChange={(e) => setModelIdsText(e.target.value)}
              placeholder="model_a, model_b, model_c"
            />
          </FormField>
          <div className="md:col-span-2">
            <FormField label="试用输入" required>
              <TextArea
                rows={3}
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="用于试用的输入文本"
              />
            </FormField>
          </div>
        </div>
        <div className="mt-3 flex justify-end">
          <Button onClick={() => runMut.mutate()} disabled={!canRun || runMut.isPending}>
            <Play size={14} /> {runMut.isPending ? "评测中…" : "运行评测"}
          </Button>
        </div>
        {Boolean(runMut.error) && (
          <div className="mt-3">
            <ErrorState error={runMut.error} />
          </div>
        )}
      </Card>

      {session && (
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm text-text-hi">
              <FlaskConical size={16} className="text-gold" />
              评测结果 · {session.results.length} 个模型
            </div>
            <Button onClick={() => setSelecting(true)}>
              <Trophy size={14} /> 选最佳
            </Button>
          </div>
          <DataTable
            columns={columns}
            data={session.results}
            searchable={false}
            exportable
            exportFileName="model-trial.csv"
          />
        </Card>
      )}

      <ConfirmDialog
        open={scoring != null}
        title={`人工评分 · ${scoring?.modelId ?? ""}`}
        confirmLabel="提交评分"
        loading={scoreMut.isPending}
        onCancel={() => setScoring(null)}
        onConfirm={() => scoreValue !== "" && scoreMut.mutate()}
        description={
          <div className="space-y-3">
            <FormField label="质量评分（≥0）" required>
              <TextInput
                type="number"
                step="0.1"
                min="0"
                value={scoreValue}
                onChange={(e) => setScoreValue(e.target.value)}
              />
            </FormField>
            {Boolean(scoreMut.error) && <ErrorState error={scoreMut.error} />}
          </div>
        }
      />

      <ConfirmDialog
        open={selecting}
        title="选出最佳模型"
        confirmLabel="确认选择"
        loading={selectMut.isPending}
        onCancel={() => setSelecting(false)}
        onConfirm={() => selectMut.mutate()}
        description={
          <div className="space-y-3">
            <p className="text-text-mid">
              将按综合分选出排名第一的模型形成选择决策。
            </p>
            <label className="flex items-center gap-2 text-sm text-text-mid">
              <input
                type="checkbox"
                checked={writeBinding}
                onChange={(e) => setWriteBinding(e.target.checked)}
                className="accent-cyan"
              />
              同时写入为该调用点的生产默认绑定
            </label>
            {selectMut.data && (
              <div className="rounded-lg border border-jade/40 bg-jade/10 p-3 text-sm text-jade">
                已选：{selectMut.data.provider_id} / {selectMut.data.model_id}
                {selectMut.data.binding_written && " · 已写入默认绑定"}
              </div>
            )}
            {Boolean(selectMut.error) && <ErrorState error={selectMut.error} />}
          </div>
        }
      />
    </div>
  );
}
