import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import { useQueryClient } from "@tanstack/react-query";
import {
  useApproveStage,
  useDriveNext,
  usePauseRun,
  useRejectStage,
  useResumeRun,
  useWorkflowRun,
} from "@/hooks/queries";
import { useEventStream } from "@/hooks/useEventStream";
import { Button, Card, ErrorText, StatusPill } from "@/components/ui";
import { cn, statusColor } from "@/lib/utils";
import {
  describeEvent,
  eventTypeZh,
  isSettled,
  stageZh,
  statusZh,
} from "@/lib/workflowI18n";

const REVIEWER = "director-001";

// 导演台：阶段流水线 + 推进/暂停/恢复 + 审批 + 实时事件流。
export function RunPage() {
  const { runId = "" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: run, isLoading, error } = useWorkflowRun(runId);
  const driveNext = useDriveNext(runId);
  const pause = usePauseRun(runId);
  const resume = useResumeRun(runId);
  const approve = useApproveStage(runId);
  const reject = useRejectStage(runId);

  // SSE：事件抵达即刷新该运行缓存（实时流光在事件流面板呈现）
  const { events, connected, reconnecting } = useEventStream(runId, () => {
    qc.invalidateQueries({ queryKey: ["run", runId] });
  });

  // 流水线各阶段成果的展开状态（按阶段名）
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  if (isLoading) return <p className="text-text-mid">载入中…</p>;
  if (error) return <ErrorText error={error} />;
  if (!run) return null;

  const waitingStage = run.stages.find((s) =>
    s.status.toLowerCase().includes("approval"),
  );

  // 进度：已落定阶段数 / 总阶段数
  const totalStages = run.stages.length;
  const settledStages = run.stages.filter((s) => isSettled(s.status)).length;
  const progressPct =
    totalStages > 0 ? Math.round((settledStages / totalStages) * 100) : 0;

  const connLabel = connected
    ? "实时连接"
    : reconnecting
      ? "重连中…"
      : "连接已断开";
  const connColor = connected
    ? "text-cyan"
    : reconnecting
      ? "text-gold"
      : "text-text-low";
  const connDot = connected
    ? "bg-cyan animate-pulse"
    : reconnecting
      ? "bg-gold animate-pulse"
      : "bg-text-low";

  return (
    <div className="space-y-6">
      <button
        onClick={() => navigate(-1)}
        className="text-sm text-text-mid hover:text-cyan"
      >
        ← 返回
      </button>

      <div className="flex items-center gap-3">
        <h1 className="font-display text-2xl">导演台</h1>
        <StatusPill status={statusZh(run.status)} />
        <span
          className={cn(
            "ml-auto flex items-center gap-1.5 text-xs",
            connColor,
          )}
        >
          <span className={cn("h-2 w-2 rounded-full", connDot)} />
          {connLabel}
        </span>
      </div>

      {/* 总进度 */}
      <div className="space-y-1">
        <div className="flex justify-between text-xs text-text-low">
          <span>总进度</span>
          <span>
            已完成 {settledStages}/{totalStages} 阶段（{progressPct}%）
          </span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-base">
          <div
            className="h-full bg-cyan transition-all"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <Button
          onClick={() => driveNext.mutate()}
          disabled={driveNext.isPending}
        >
          {driveNext.isPending ? "推进中…" : "推进下一阶段"}
        </Button>
        <Button variant="ghost" onClick={() => pause.mutate()}>
          暂停
        </Button>
        <Button variant="ghost" onClick={() => resume.mutate()}>
          恢复
        </Button>
        <Button
          variant="ghost"
          onClick={() => navigate(`/runs/${runId}/compose`)}
        >
          前往合成
        </Button>
      </div>
      <ErrorText error={driveNext.error} />

      <div className="grid gap-6 lg:grid-cols-3">
        {/* 阶段流水线 */}
        <Card className="lg:col-span-2">
          <h2 className="mb-4 font-display text-lg">阶段流水线</h2>
          <div className="space-y-2">
            {run.stages.map((stage, i) => (
              <motion.div
                key={stage.stage_name}
                initial={{ opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.04 }}
                className="rounded-lg border border-border"
              >
                <button
                  type="button"
                  disabled={!stage.result && !stage.error_message}
                  onClick={() =>
                    setExpanded((prev) => ({
                      ...prev,
                      [stage.stage_name]: !prev[stage.stage_name],
                    }))
                  }
                  className="flex w-full items-center justify-between px-4 py-3 text-left disabled:cursor-default"
                >
                  <div className="flex items-center gap-3">
                    <span className="text-xs text-text-low">{i + 1}</span>
                    <span className="font-medium">{stageZh(stage.stage_name)}</span>
                    {(stage.result || stage.error_message) && (
                      <span className="text-xs text-text-low">
                        {expanded[stage.stage_name] ? "收起 ▲" : "查看成果 ▼"}
                      </span>
                    )}
                  </div>
                  <span className={cn("text-sm", statusColor(stage.status))}>
                    {statusZh(stage.status)}
                  </span>
                </button>
                {expanded[stage.stage_name] &&
                  (stage.result || stage.error_message) && (
                    <div className="border-t border-border px-4 py-3">
                      {stage.error_message && (
                        <p className="mb-2 text-xs text-red-400">
                          失败：{stage.error_message}
                        </p>
                      )}
                      {stage.result && (
                        <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words text-xs leading-relaxed text-text-mid">
                          {stage.result}
                        </pre>
                      )}
                    </div>
                  )}
              </motion.div>
            ))}
          </div>
        </Card>

        {/* 实时事件流 */}
        <Card>
          <h2 className="mb-4 font-display text-lg">实时事件流</h2>
          <div className="space-y-2 max-h-96 overflow-auto">
            <AnimatePresence initial={false}>
              {events.length === 0 && (
                <p className="text-sm text-text-low">等待事件…</p>
              )}
              {events.map((evt, i) => (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, x: 12 }}
                  animate={{ opacity: 1, x: 0 }}
                  className="rounded-md border-l-2 border-cyan/60 bg-base/60 px-3 py-2 text-xs"
                >
                  <p className="text-cyan">{eventTypeZh(evt.event_type)}</p>
                  <p className="text-text-mid">{describeEvent(evt)}</p>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        </Card>
      </div>

      {/* 审批门禁 */}
      {waitingStage && (
        <Card className="border-gold/40">
          <h2 className="font-display text-lg text-gold">需要审批</h2>
          <p className="text-sm text-text-mid">
            阶段 <span className="text-text-hi">{stageZh(waitingStage.stage_name)}</span>{" "}
            等待审批决策。请先审阅下方生成成果，再决定通过或驳回。
          </p>
          {waitingStage.result ? (
            <div className="mt-3 rounded-md border border-border bg-base/60 p-3">
              <p className="mb-2 text-xs text-text-low">
                {waitingStage.label ?? stageZh(waitingStage.stage_name)} 生成成果
              </p>
              <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words text-xs leading-relaxed text-text-mid">
                {waitingStage.result}
              </pre>
            </div>
          ) : (
            <p className="mt-3 text-xs text-text-low">（该阶段未产出可展示成果）</p>
          )}
          <div className="mt-3 flex gap-3">
            <Button
              onClick={() =>
                approve.mutate({
                  stage: waitingStage.stage_name,
                  body: { reviewer_id: REVIEWER, comment: "通过" },
                })
              }
            >
              通过
            </Button>
            <Button
              variant="danger"
              onClick={() =>
                reject.mutate({
                  stage: waitingStage.stage_name,
                  body: { reviewer_id: REVIEWER, comment: "打回重做" },
                })
              }
            >
              驳回
            </Button>
          </div>
          <ErrorText error={approve.error ?? reject.error} />
        </Card>
      )}
    </div>
  );
}
